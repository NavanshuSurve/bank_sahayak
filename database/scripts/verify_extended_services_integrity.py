"""PostgreSQL concurrency and rollback probes for loan/service creation."""

from __future__ import annotations

import os
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
os.environ["TEST_DB_NAME"] = "bank_sahayak_test"
os.environ["DJANGO_SETTINGS_MODULE"] = "config.test_settings"
sys.path.insert(0, str(ROOT))

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.db import close_old_connections  # noqa: E402
from django.test import RequestFactory  # noqa: E402
from django.utils import timezone as django_timezone  # noqa: E402
from rest_framework.authtoken.models import Token  # noqa: E402
from rest_framework.response import Response  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

from banking.idempotency import request_fingerprint, run_idempotent  # noqa: E402
from banking.loans.models import Loans  # noqa: E402
from banking.models import CustomerProfile, Customers, IdempotencyRecord  # noqa: E402
from banking.service_requests.models import ServiceRequests  # noqa: E402

settings.ALLOWED_HOSTS = list(settings.ALLOWED_HOSTS) + ["testserver"]
User = get_user_model()


def fixture():
    customer = Customers.objects.create(
        customer_id=uuid.uuid4(), customer_code=f"X{uuid.uuid4().hex[:9].upper()}",
        full_name="Extended Probe Customer", customer_status="ACTIVE", created_at=datetime.now(timezone.utc),
    )
    user = User.objects.create_user(username=f"extended_probe_{uuid.uuid4().hex[:8]}", password="safe-test-password-123")
    CustomerProfile.objects.create(user=user, customer=customer)
    token = Token.objects.create(user=user)
    return customer, user, token


def api_call(token, path, payload, key):
    close_old_connections()
    try:
        client = APIClient()
        client.credentials(
            HTTP_AUTHORIZATION=f"Token {token.key}",
            HTTP_X_BANKSAHAYAK_SERVICE_KEY=settings.BANK_SAHAYAK_SERVICE_KEY,
        )
        return client.post(path, payload, format="json", HTTP_IDEMPOTENCY_KEY=key)
    finally:
        close_old_connections()


def loan_payload(amount="100.00"):
    return {"loan_type": "PERSONAL", "principal_amount": amount, "annual_interest_rate": "10.00", "tenure_months": 12}


def request_payload(description="Need a statement"):
    return {"category": "ACCOUNT", "description": description, "priority": "LOW"}


def concurrent_creation(token, path, payload_one, payload_two, key, model, label):
    entered = threading.Event()
    second_started = threading.Event()
    results = []
    errors = []

    import banking.loans.views as loan_views
    import banking.service_requests.views as request_views
    target = loan_views.LoanCreateSerializer if path == "/api/loans/" else request_views.ServiceRequestCreateSerializer
    original = target.create
    calls = {"count": 0}
    lock = threading.Lock()

    def wrapped(serializer, validated_data):
        with lock:
            calls["count"] += 1
            first = calls["count"] == 1
        if first:
            entered.set()
            if not second_started.wait(timeout=10):
                raise RuntimeError(f"second {label} request did not start")
        return original(serializer, validated_data)

    target.create = wrapped

    def worker(payload, is_second):
        try:
            if is_second:
                if not entered.wait(timeout=10):
                    raise RuntimeError(f"first {label} request did not enter creation")
                second_started.set()
            results.append(api_call(token, path, payload, key))
        except Exception as exc:
            errors.append(exc)

    try:
        threads = [threading.Thread(target=worker, args=(payload_one, False)), threading.Thread(target=worker, args=(payload_two, True))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
        if any(thread.is_alive() for thread in threads):
            raise RuntimeError(f"concurrent {label} probe timed out")
    finally:
        target.create = original
    if errors or sorted(response.status_code for response in results) != [201, 201] or calls["count"] != 1:
        raise RuntimeError(f"unexpected concurrent {label}: {errors}, {[r.status_code for r in results]}, calls={calls['count']}")
    if model.objects.count() != 1:
        raise RuntimeError(f"duplicate {label} records created")
    print(f"Concurrent duplicate {label} probe: passed")


def concurrent_conflict(token, path, payload_one, payload_two, key, model, label):
    entered = threading.Event()
    second_started = threading.Event()
    results = []
    errors = []
    import banking.loans.views as loan_views
    import banking.service_requests.views as request_views
    target = loan_views.LoanCreateSerializer if path == "/api/loans/" else request_views.ServiceRequestCreateSerializer
    original = target.create
    calls = {"count": 0}
    lock = threading.Lock()

    def wrapped(serializer, validated_data):
        with lock:
            calls["count"] += 1
            first = calls["count"] == 1
        if first:
            entered.set()
            second_started.wait(timeout=10)
        return original(serializer, validated_data)

    target.create = wrapped

    def worker(payload, is_second):
        try:
            if is_second:
                if not entered.wait(timeout=10):
                    raise RuntimeError("first conflict request did not enter creation")
                second_started.set()
            results.append(api_call(token, path, payload, key))
        except Exception as exc:
            errors.append(exc)

    try:
        threads = [threading.Thread(target=worker, args=(payload_one, False)), threading.Thread(target=worker, args=(payload_two, True))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
    finally:
        target.create = original
    if errors or sorted(response.status_code for response in results) != [201, 409] or calls["count"] != 1:
        raise RuntimeError(f"unexpected conflicting {label}: {errors}, {[r.status_code for r in results]}, calls={calls['count']}")
    if model.objects.count() != 1:
        raise RuntimeError(f"conflicting {label} changed record count")
    print(f"Concurrent conflicting {label} probe: passed")


def concurrent_distinct_service_requests(token, customer):
    barrier = threading.Barrier(2)
    results = []
    errors = []

    def worker(key, description):
        try:
            close_old_connections()
            barrier.wait(timeout=10)
            results.append(api_call(token, "/api/service-requests/", request_payload(description), key))
        except Exception as exc:
            errors.append(exc)

    threads = [
        threading.Thread(target=worker, args=("request-distinct-1", "First request")),
        threading.Thread(target=worker, args=("request-distinct-2", "Second request")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    if errors or sorted(response.status_code for response in results) != [201, 201]:
        raise RuntimeError(f"unexpected distinct service requests: {errors}, {[r.status_code for r in results]}")
    rows = list(ServiceRequests.objects.filter(customer=customer))
    if len(rows) != 2 or len({row.ticket_number for row in rows}) != 2:
        raise RuntimeError("distinct service requests did not create unique tickets")
    print("Concurrent distinct service-request probe: passed")


def rollback_retry(customer, user, kind):
    is_loan = kind == "loan"
    operation = "loan_create" if is_loan else "service_request_create"
    key = f"rollback-{kind}"
    payload = loan_payload() if is_loan else request_payload()
    fingerprint = request_fingerprint(operation, payload)
    request = RequestFactory().post("/", HTTP_IDEMPOTENCY_KEY=key)
    request.user = user
    failed = {"value": True}

    def handler():
        if is_loan:
            obj = Loans.objects.create(
                loan_id=uuid.uuid4(), customer=customer, loan_type="PERSONAL",
                principal_amount="100.00", annual_interest_rate="10.00", tenure_months=12,
                outstanding_amount="100.00", loan_status="PENDING", created_at=django_timezone.now(),
            )
            result = {"id": str(obj.loan_id)}
        else:
            obj = ServiceRequests.objects.create(
                request_id=uuid.uuid4(), ticket_number=f"RB-{uuid.uuid4().hex[:12].upper()}",
                customer=customer, category="ACCOUNT", description="Need a statement", priority="LOW",
                status="OPEN", created_at=django_timezone.now(), updated_at=django_timezone.now(),
            )
            result = {"ticket": obj.ticket_number}
        if failed["value"]:
            failed["value"] = False
            raise RuntimeError(f"injected {kind} failure")
        return Response(result, status=201)

    try:
        run_idempotent(request, operation, fingerprint, handler)
    except RuntimeError as exc:
        if str(exc) != f"injected {kind} failure":
            raise
    model = Loans if is_loan else ServiceRequests
    if model.objects.filter(customer=customer).count() != 0 or IdempotencyRecord.objects.filter(key=key).exists():
        raise RuntimeError(f"{kind} rollback left state behind")
    response = run_idempotent(request, operation, fingerprint, handler)
    if response.status_code != 201 or model.objects.filter(customer=customer).count() != 1 or IdempotencyRecord.objects.filter(key=key).count() != 1:
        raise RuntimeError(f"{kind} retry did not commit exactly once")
    print(f"{kind.title()} retry-after-rollback probe: passed")


def main():
    customer, user, token = fixture()
    try:
        concurrent_creation(token, "/api/loans/", loan_payload(), loan_payload("100"), "loan-duplicate", Loans, "loan")
        Loans.objects.filter(customer=customer).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        concurrent_conflict(token, "/api/loans/", loan_payload(), loan_payload("200.00"), "loan-conflict", Loans, "loan")
        Loans.objects.filter(customer=customer).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        concurrent_creation(token, "/api/service-requests/", request_payload(), request_payload(), "request-duplicate", ServiceRequests, "service-request")
        ServiceRequests.objects.filter(customer=customer).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        concurrent_conflict(token, "/api/service-requests/", request_payload(), request_payload("Different"), "request-conflict", ServiceRequests, "service-request")
        ServiceRequests.objects.filter(customer=customer).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        concurrent_distinct_service_requests(token, customer)
        ServiceRequests.objects.filter(customer=customer).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        rollback_retry(customer, user, "loan")
        Loans.objects.filter(customer=customer).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        rollback_retry(customer, user, "service-request")
    finally:
        Loans.objects.filter(customer=customer).delete()
        ServiceRequests.objects.filter(customer=customer).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        CustomerProfile.objects.filter(user=user).delete()
        Token.objects.filter(user=user).delete()
        User.objects.filter(pk=user.pk).delete()
        Customers.objects.filter(pk=customer.pk).delete()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
