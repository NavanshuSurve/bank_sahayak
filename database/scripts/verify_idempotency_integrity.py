"""Run PostgreSQL concurrency probes for money-movement idempotency."""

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

settings.ALLOWED_HOSTS = list(settings.ALLOWED_HOSTS) + ["testserver"]

from django.contrib.auth import get_user_model  # noqa: E402
from django.db import close_old_connections  # noqa: E402
from rest_framework.authtoken.models import Token  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402
from rest_framework.response import Response  # noqa: E402

from banking import services  # noqa: E402
from banking.accounts.models import Accounts  # noqa: E402
from banking.models import CustomerProfile, Customers, IdempotencyRecord  # noqa: E402
from banking.transactions.models import Transactions  # noqa: E402

User = get_user_model()


def account(customer, balance):
    return Accounts.objects.create(
        account_id=uuid.uuid4(), account_number=f"Q{uuid.uuid4().hex[:12].upper()}",
        customer=customer, account_type="SAVINGS", balance=balance, currency="INR",
        account_status="ACTIVE", opened_at=datetime.now(timezone.utc),
    )


def fixture():
    customer = Customers.objects.create(
        customer_id=uuid.uuid4(), customer_code=f"Q{uuid.uuid4().hex[:9].upper()}",
        full_name="Idempotency Probe", customer_status="ACTIVE",
        created_at=datetime.now(timezone.utc),
    )
    destination_customer = Customers.objects.create(
        customer_id=uuid.uuid4(), customer_code=f"Q{uuid.uuid4().hex[:9].upper()}",
        full_name="Idempotency Destination", customer_status="ACTIVE",
        created_at=datetime.now(timezone.utc),
    )
    source = account(customer, "100.00")
    destination = account(destination_customer, "100.00")
    user = User.objects.create_user(
        username=f"probe_{uuid.uuid4().hex[:10]}", password="safe-test-password-123"
    )
    CustomerProfile.objects.create(user=user, customer=customer)
    token = Token.objects.create(user=user)
    return customer, source, destination, user, token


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


def concurrent_transfer_requests(source, destination, token, conflicting=False):
    entered = threading.Event()
    second_started = threading.Event()
    original = services.transfer
    calls = {"count": 0}
    calls_lock = threading.Lock()

    def wrapped(*args, **kwargs):
        with calls_lock:
            calls["count"] += 1
            first = calls["count"] == 1
        if first:
            entered.set()
            if not second_started.wait(timeout=10):
                raise RuntimeError("second transfer request did not start")
        return original(*args, **kwargs)

    setattr(services, "transfer", wrapped)
    results = []
    errors = []
    key = "conflicting-transfer-key" if conflicting else "duplicate-transfer-key"

    def worker(amount, is_second=False):
        try:
            if is_second:
                if not entered.wait(timeout=10):
                    raise RuntimeError("first transfer did not enter handler")
                second_started.set()
            results.append(api_call(
                token,
                f"/api/accounts/{source.account_number}/transfer/",
                {"amount": amount, "destination_account_number": destination.account_number},
                key,
            ))
        except Exception as exc:
            errors.append(exc)

    try:
        threads = [threading.Thread(target=worker, args=("20.00" if conflicting else "10.00", False)),
                   threading.Thread(target=worker, args=("30.00" if conflicting else "10.00", True))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
        if any(thread.is_alive() for thread in threads):
            raise RuntimeError("concurrent transfer request probe timed out")
    finally:
        services.transfer = original
    statuses = sorted(response.status_code for response in results)
    expected = [201, 409] if conflicting else [201, 201]
    if errors or statuses != expected or calls["count"] != 1:
        raise RuntimeError(f"unexpected transfer request results: {statuses}, calls={calls['count']}")
    source.refresh_from_db()
    destination.refresh_from_db()
    expected_source = 80 if conflicting else 90
    expected_destination = 120 if conflicting else 110
    if source.balance != expected_source or destination.balance != expected_destination:
        raise RuntimeError("concurrent transfer request changed balances unexpectedly")
    if Transactions.objects.filter(transaction_type="TRANSFER_OUT").count() != 1:
        raise RuntimeError("concurrent transfer request produced duplicate transfer rows")
    if IdempotencyRecord.objects.filter(key=key).count() != 1:
        raise RuntimeError("concurrent transfer request produced incorrect idempotency rows")
    label = "conflicting" if conflicting else "identical"
    print(f"Concurrent {label} transfer request probe: passed")


def concurrent_duplicate_operation(account_obj, token, path, service_name, expected_balance, key):
    entered = threading.Event()
    second_started = threading.Event()
    original = getattr(services, service_name)
    calls = {"count": 0}
    calls_lock = threading.Lock()

    def wrapped(*args, **kwargs):
        with calls_lock:
            calls["count"] += 1
            first = calls["count"] == 1
        if first:
            entered.set()
            if not second_started.wait(timeout=10):
                raise RuntimeError("second duplicate request did not start")
        return original(*args, **kwargs)

    setattr(services, service_name, wrapped)
    results = []
    errors = []

    def first_worker():
        try:
            results.append(api_call(token, path, {"amount": "10.00"}, key))
        except Exception as exc:
            errors.append(exc)

    def second_worker():
        try:
            if not entered.wait(timeout=10):
                raise RuntimeError("first request did not enter financial handler")
            second_started.set()
            results.append(api_call(token, path, {"amount": "10.00"}, key))
        except Exception as exc:
            errors.append(exc)

    try:
        threads = [threading.Thread(target=first_worker), threading.Thread(target=second_worker)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
        if any(thread.is_alive() for thread in threads):
            raise RuntimeError("duplicate request probe timed out")
    finally:
        setattr(services, service_name, original)
    if errors or sorted(response.status_code for response in results) != [201, 201] or calls["count"] != 1:
        raise RuntimeError(f"unexpected duplicate results: {[r.status_code for r in results]}, calls={calls['count']}")
    account_obj.refresh_from_db()
    if account_obj.balance != expected_balance or Transactions.objects.filter(account=account_obj).count() != 1:
        raise RuntimeError("duplicate request changed financial state more than once")
    print(f"Concurrent duplicate {service_name} probe: passed (one execution, two successful responses)")


def concurrent_duplicate_withdrawal(source, token):
    concurrent_duplicate_operation(
        source, token, f"/api/accounts/{source.account_number}/withdraw/",
        "withdraw", 90, "duplicate-withdrawal-key",
    )


def concurrent_duplicate_deposit(source, token):
    concurrent_duplicate_operation(
        source, token, f"/api/accounts/{source.account_number}/deposit/",
        "deposit", 110, "duplicate-deposit-key",
    )


def concurrent_transfers(source, destination, customer):
    barrier = threading.Barrier(2)
    outcomes = []

    def worker():
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            try:
                services.transfer(source.account_number, destination.account_number, "75.00", customer=customer)
                outcomes.append("success")
            except services.InsufficientFunds:
                outcomes.append("insufficient")
        finally:
            close_old_connections()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    if any(thread.is_alive() for thread in threads):
        raise RuntimeError("concurrent transfer probe timed out")
    source.refresh_from_db()
    destination.refresh_from_db()
    if sorted(outcomes) != ["insufficient", "success"] or source.balance != 25 or destination.balance != 175:
        raise RuntimeError(f"unexpected transfer result: {outcomes}, balances={source.balance}/{destination.balance}")
    if Transactions.objects.filter(reference_number__startswith="TRF-").count() != 2:
        raise RuntimeError("transfer did not produce exactly one ledger pair")
    print("Concurrent transfer probe: passed (one success, one insufficient-funds rejection)")


def opposing_transfers(source, destination, source_customer, destination_customer):
    barrier = threading.Barrier(2)
    outcomes = []

    def worker(source_number, destination_number, customer):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            services.transfer(source_number, destination_number, "10.00", customer=customer)
            outcomes.append("success")
        finally:
            close_old_connections()

    threads = [
        threading.Thread(target=worker, args=(source.account_number, destination.account_number, source_customer)),
        threading.Thread(target=worker, args=(destination.account_number, source.account_number, destination_customer)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    if any(thread.is_alive() for thread in threads) or outcomes != ["success", "success"]:
        raise RuntimeError(f"opposing transfer deadlock or failure: {outcomes}")
    source.refresh_from_db()
    destination.refresh_from_db()
    if source.balance != 100 or destination.balance != 100:
        raise RuntimeError("opposing transfers did not conserve balances")
    print("Opposing concurrent transfer probe: passed (both completed without deadlock)")


def rollback_after_financial_execution(source, customer, user):
    from banking.idempotency import request_fingerprint, run_idempotent
    from django.test import RequestFactory

    request = RequestFactory().post("/", HTTP_IDEMPOTENCY_KEY="rollback-key")
    request.user = user
    fingerprint = request_fingerprint("withdrawal", {"account_number": source.account_number, "amount": "10.00", "description": "Cash withdrawal"})
    try:
        def handler():
            services.withdraw(source.account_number, "10.00", customer=customer)
            raise RuntimeError("injected persistence failure")
        run_idempotent(request, "withdrawal", fingerprint, handler)
    except RuntimeError as exc:
        if str(exc) != "injected persistence failure":
            raise
    source.refresh_from_db()
    if source.balance != 100 or Transactions.objects.filter(account=source).exists() or IdempotencyRecord.objects.filter(key="rollback-key").exists():
        raise RuntimeError("rollback probe left financial or idempotency state")
    print("Failure-after-execution rollback probe: passed")


def retry_after_rollback(source, destination, customer, user):
    from banking.idempotency import request_fingerprint, run_idempotent
    from django.test import RequestFactory

    request = RequestFactory().post("/", HTTP_IDEMPOTENCY_KEY="retry-key")
    request.user = user
    fingerprint = request_fingerprint("transfer", {
        "source_account_number": source.account_number,
        "destination_account_number": destination.account_number,
        "amount": "10.00",
        "description": f"Transfer to {destination.account_number}",
    })
    failed = {"value": True}

    def handler():
        result = services.transfer(
            source.account_number, destination.account_number, "10.00",
            description=f"Transfer to {destination.account_number}", customer=customer,
        )
        if failed["value"]:
            failed["value"] = False
            raise RuntimeError("injected retry failure")
        return Response({"message": result["message"]}, status=201)

    try:
        run_idempotent(request, "transfer", fingerprint, handler)
    except RuntimeError as exc:
        if str(exc) != "injected retry failure":
            raise
    source.refresh_from_db()
    destination.refresh_from_db()
    if source.balance != 100 or destination.balance != 100 or IdempotencyRecord.objects.filter(key="retry-key").exists():
        raise RuntimeError("failed retry attempt was not rolled back")
    result = run_idempotent(request, "transfer", fingerprint, handler)
    if result.status_code != 201 or result.data["message"] != "Transfer completed." or IdempotencyRecord.objects.filter(key="retry-key").count() != 1:
        raise RuntimeError("successful retry did not persist its result")
    source.refresh_from_db()
    destination.refresh_from_db()
    if source.balance != 90 or destination.balance != 110 or Transactions.objects.filter(transaction_type="TRANSFER_OUT").count() != 1:
        raise RuntimeError("successful retry produced incorrect financial state")
    print("Retry-after-rollback probe: passed")


def main():
    if os.getenv("TEST_DB_NAME") != "bank_sahayak_test":
        raise RuntimeError("Refusing to run outside bank_sahayak_test")
    customer, source, destination, user, token = fixture()
    admin = None
    try:
        concurrent_duplicate_withdrawal(source, token)
        source.refresh_from_db()
        source.balance = 100
        source.save(update_fields=["balance"])
        Transactions.objects.filter(account__in=[source, destination]).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        admin = User.objects.create_user(
            username=f"admin_probe_{uuid.uuid4().hex[:10]}",
            password="safe-test-password-123", is_staff=True,
        )
        admin_token = Token.objects.create(user=admin)
        concurrent_duplicate_deposit(source, admin_token)
        source.refresh_from_db()
        source.balance = 100
        source.save(update_fields=["balance"])
        Transactions.objects.filter(account__in=[source, destination]).delete()
        IdempotencyRecord.objects.filter(user__in=[user, admin]).delete()
        concurrent_transfer_requests(source, destination, token)
        source.refresh_from_db()
        destination.refresh_from_db()
        source.balance = 100
        destination.balance = 100
        source.save(update_fields=["balance"])
        destination.save(update_fields=["balance"])
        Transactions.objects.filter(account__in=[source, destination]).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        concurrent_transfer_requests(source, destination, token, conflicting=True)
        source.refresh_from_db()
        destination.refresh_from_db()
        source.balance = 100
        destination.balance = 100
        source.save(update_fields=["balance"])
        destination.save(update_fields=["balance"])
        Transactions.objects.filter(account__in=[source, destination]).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        retry_after_rollback(source, destination, customer, user)
        source.refresh_from_db()
        destination.refresh_from_db()
        source.balance = 100
        destination.balance = 100
        source.save(update_fields=["balance"])
        destination.save(update_fields=["balance"])
        Transactions.objects.filter(account__in=[source, destination]).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        concurrent_transfers(source, destination, customer)
        source.refresh_from_db()
        destination.refresh_from_db()
        source.balance = 100
        destination.balance = 100
        source.save(update_fields=["balance"])
        destination.save(update_fields=["balance"])
        Transactions.objects.filter(account__in=[source, destination]).delete()
        opposing_transfers(source, destination, customer, destination.customer)
        source.refresh_from_db()
        destination.refresh_from_db()
        Transactions.objects.filter(account__in=[source, destination]).delete()
        rollback_after_financial_execution(source, customer, user)
    finally:
        Transactions.objects.filter(account__in=[source, destination]).delete()
        IdempotencyRecord.objects.filter(user__in=[user, admin] if admin else [user]).delete()
        Accounts.objects.filter(account_id__in=[source.account_id, destination.account_id]).delete()
        CustomerProfile.objects.filter(user=user).delete()
        Token.objects.filter(user=user).delete()
        User.objects.filter(pk=user.pk).delete()
        if admin is not None:
            Token.objects.filter(user=admin).delete()
            User.objects.filter(pk=admin.pk).delete()
        Customers.objects.filter(customer_id__in=[customer.customer_id, destination.customer_id]).delete()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
