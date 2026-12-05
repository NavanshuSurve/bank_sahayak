"""PostgreSQL concurrency and rollback probes for card blocking."""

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
from django.db import close_old_connections  # noqa: E402
from django.test import RequestFactory  # noqa: E402
from django.utils import timezone as django_timezone  # noqa: E402
from rest_framework.authtoken.models import Token  # noqa: E402
from rest_framework.response import Response  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

from banking.cards.services import block_card  # noqa: E402
from banking.idempotency import request_fingerprint, run_idempotent  # noqa: E402
from banking.accounts.models import Accounts  # noqa: E402
from banking.models import BankCard, CustomerProfile, Customers, IdempotencyRecord  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

settings.ALLOWED_HOSTS = list(settings.ALLOWED_HOSTS) + ["testserver"]

User = get_user_model()


def fixture():
    customer = Customers.objects.create(
        customer_id=uuid.uuid4(), customer_code=f"P{uuid.uuid4().hex[:9].upper()}",
        full_name="Card Probe", customer_status="ACTIVE", created_at=datetime.now(timezone.utc),
    )
    account = Accounts.objects.create(
        account_id=uuid.uuid4(), account_number=f"P{uuid.uuid4().hex[:12].upper()}",
        customer=customer, account_type="SAVINGS", balance="100.00", currency="INR",
        account_status="ACTIVE", opened_at=datetime.now(timezone.utc),
    )
    user = User.objects.create_user(username=f"card_probe_{uuid.uuid4().hex[:8]}", password="safe-test-password-123")
    CustomerProfile.objects.create(user=user, customer=customer)
    token = Token.objects.create(user=user)
    return customer, account, user, token


def api_call(token, card, key, reason="LOST"):
    close_old_connections()
    try:
        client = APIClient()
        client.credentials(
            HTTP_AUTHORIZATION=f"Token {token.key}",
            HTTP_X_BANKSAHAYAK_SERVICE_KEY=settings.BANK_SAHAYAK_SERVICE_KEY,
        )
        return client.post(f"/api/cards/{card.card_id}/block/", {"reason": reason}, format="json", HTTP_IDEMPOTENCY_KEY=key)
    finally:
        close_old_connections()


def concurrent_duplicate(customer, account, user, token):
    card = BankCard.objects.create(
        card_id=uuid.uuid4(), account=account, card_last_four="1111", card_label="Duplicate",
        card_type="DEBIT", status="ACTIVE", issued_at=django_timezone.now(),
    )
    entered = threading.Event()
    second_started = threading.Event()
    original = block_card
    calls = {"count": 0}
    lock = threading.Lock()

    def wrapped(*args, **kwargs):
        with lock:
            calls["count"] += 1
            first = calls["count"] == 1
        if first:
            entered.set()
            if not second_started.wait(timeout=10):
                raise RuntimeError("duplicate card request did not start")
        return original(*args, **kwargs)

    import banking.cards.views as card_views
    card_views.block_card = wrapped
    results = []
    errors = []

    def first():
        try:
            results.append(api_call(token, card, "card-duplicate-key"))
        except Exception as exc:
            errors.append(exc)

    def second():
        try:
            if not entered.wait(timeout=10):
                raise RuntimeError("first card request did not enter handler")
            second_started.set()
            results.append(api_call(token, card, "card-duplicate-key"))
        except Exception as exc:
            errors.append(exc)

    try:
        threads = [threading.Thread(target=first), threading.Thread(target=second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
        if any(thread.is_alive() for thread in threads):
            raise RuntimeError("duplicate card probe timed out")
    finally:
        card_views.block_card = original
    if errors or sorted(response.status_code for response in results) != [200, 200] or calls["count"] != 1:
        raise RuntimeError(f"unexpected duplicate card results: {errors}, {[r.status_code for r in results]}, calls={calls['count']}")
    card.refresh_from_db()
    if card.status != "BLOCKED" or card.block_reason != "LOST":
        raise RuntimeError("duplicate card request did not persist one block")
    print("Concurrent duplicate card block probe: passed")
    return card


def concurrent_different_keys(customer, account, token):
    card = BankCard.objects.create(
        card_id=uuid.uuid4(), account=account, card_last_four="2222", card_label="Different keys",
        card_type="DEBIT", status="ACTIVE", issued_at=django_timezone.now(),
    )
    entered = threading.Event()
    second_started = threading.Event()
    import banking.cards.views as card_views
    original = card_views.block_card
    calls = {"count": 0}
    lock = threading.Lock()

    def wrapped(*args, **kwargs):
        with lock:
            calls["count"] += 1
            first = calls["count"] == 1
        if first:
            entered.set()
            second_started.wait(timeout=10)
        return original(*args, **kwargs)

    card_views.block_card = wrapped
    results = []
    errors = []

    def worker(key):
        try:
            if key == "different-key-2":
                if not entered.wait(timeout=10):
                    raise RuntimeError("first different-key request did not start")
                second_started.set()
            results.append(api_call(token, card, key))
        except Exception as exc:
            errors.append(exc)

    try:
        threads = [threading.Thread(target=worker, args=("different-key-1",)), threading.Thread(target=worker, args=("different-key-2",))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
    finally:
        card_views.block_card = original
    if errors or sorted(response.status_code for response in results) != [200, 409] or calls["count"] != 2:
        raise RuntimeError(f"unexpected different-key card results: {errors}, {[r.status_code for r in results]}, calls={calls['count']}")
    card.refresh_from_db()
    if card.status != "BLOCKED" or card.block_reason != "LOST":
        raise RuntimeError("different-key card requests changed block metadata unexpectedly")
    print("Concurrent different-key card block probe: passed")
    return card


def retry_after_rollback(customer, account, user):
    card = BankCard.objects.create(
        card_id=uuid.uuid4(), account=account, card_last_four="3333", card_label="Retry",
        card_type="DEBIT", status="ACTIVE", issued_at=django_timezone.now(),
    )
    request = RequestFactory().post("/", HTTP_IDEMPOTENCY_KEY="card-retry-key")
    request.user = user
    fingerprint = request_fingerprint("card_block", {"card_id": str(card.card_id), "reason": "DAMAGED"})
    failed = {"value": True}

    def handler():
        result = block_card(card.card_id, customer, "DAMAGED")
        if failed["value"]:
            failed["value"] = False
            raise RuntimeError("injected card retry failure")
        return Response({"status": result.status}, status=200)

    try:
        run_idempotent(request, "card_block", fingerprint, handler)
    except RuntimeError as exc:
        if str(exc) != "injected card retry failure":
            raise
    card.refresh_from_db()
    if card.status != "ACTIVE" or IdempotencyRecord.objects.filter(key="card-retry-key").exists():
        raise RuntimeError("card rollback left state behind")
    response = run_idempotent(request, "card_block", fingerprint, handler)
    card.refresh_from_db()
    if response.status_code != 200 or card.status != "BLOCKED" or IdempotencyRecord.objects.filter(key="card-retry-key").count() != 1:
        raise RuntimeError("card retry did not commit one block")
    print("Card retry-after-rollback probe: passed")
    return card


def main():
    customer, account, user, token = fixture()
    cards = []
    try:
        cards.append(concurrent_duplicate(customer, account, user, token))
        cards.append(concurrent_different_keys(customer, account, token))
        cards.append(retry_after_rollback(customer, account, user))
    finally:
        BankCard.objects.filter(account=account).delete()
        IdempotencyRecord.objects.filter(user=user).delete()
        CustomerProfile.objects.filter(user=user).delete()
        Token.objects.filter(user=user).delete()
        User.objects.filter(pk=user.pk).delete()
        Accounts.objects.filter(pk=account.pk).delete()
        Customers.objects.filter(pk=customer.pk).delete()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
