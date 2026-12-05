"""Exercise rollback and row-locking behavior only in bank_sahayak_test."""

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
if os.getenv("TEST_DB_ADMIN_USER"):
    os.environ["DB_USER"] = os.environ["TEST_DB_ADMIN_USER"]
else:
    raise RuntimeError("TEST_DB_ADMIN_USER is required.")
os.environ["TEST_DB_NAME"] = "bank_sahayak_test"
os.environ["DJANGO_SETTINGS_MODULE"] = "config.test_settings"
sys.path.insert(0, str(ROOT))

import django  # noqa: E402

django.setup()

from django.db import close_old_connections  # noqa: E402

from banking import services  # noqa: E402
from banking.accounts.models import Accounts  # noqa: E402
from banking.models import Customers  # noqa: E402
from banking.transactions.models import Transactions  # noqa: E402


def fixture():
    customer = Customers.objects.create(
        customer_id=uuid.uuid4(),
        customer_code=f"I{uuid.uuid4().hex[:8].upper()}",
        full_name="Integrity Test Customer",
        customer_status="ACTIVE",
        created_at=datetime.now(timezone.utc),
    )
    source = Accounts.objects.create(
        account_id=uuid.uuid4(),
        account_number=f"I{uuid.uuid4().hex[:10].upper()}",
        customer=customer,
        account_type="SAVINGS",
        balance="100.00",
        currency="INR",
        account_status="ACTIVE",
        opened_at=datetime.now(timezone.utc),
    )
    destination = Accounts.objects.create(
        account_id=uuid.uuid4(),
        account_number=f"I{uuid.uuid4().hex[:10].upper()}",
        customer=customer,
        account_type="SAVINGS",
        balance="100.00",
        currency="INR",
        account_status="ACTIVE",
        opened_at=datetime.now(timezone.utc),
    )
    return customer, source, destination


def cleanup(customer, accounts):
    Transactions.objects.filter(account__in=accounts).delete()
    Accounts.objects.filter(account_id__in=[account.account_id for account in accounts]).delete()
    Customers.objects.filter(customer_id=customer.customer_id).delete()


def main() -> int:
    connection_name = os.environ.get("TEST_DB_NAME")
    if connection_name != "bank_sahayak_test":
        raise RuntimeError("Refusing to run integrity checks outside bank_sahayak_test.")

    customer, source, destination = fixture()
    try:
        original_create = services._create_transaction
        calls = {"count": 0}

        def fail_on_second(*args, **kwargs):
            calls["count"] += 1
            if calls["count"] == 2:
                raise RuntimeError("intentional test failure")
            return original_create(*args, **kwargs)

        services._create_transaction = fail_on_second
        try:
            services.transfer(
                source.account_number,
                destination.account_number,
                "25.00",
                customer=customer,
            )
        except RuntimeError as exc:
            if str(exc) != "intentional test failure":
                raise
        finally:
            services._create_transaction = original_create
        source.refresh_from_db()
        destination.refresh_from_db()
        if source.balance != 100 or destination.balance != 100 or Transactions.objects.filter(account__in=[source, destination]).exists():
            raise RuntimeError("transfer rollback did not restore balances and ledger rows")
        print("Atomic rollback probe: passed")

        barrier = threading.Barrier(2)
        outcomes: list[str] = []

        def withdraw_worker():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                services.withdraw(source.account_number, "75.00", customer=customer)
                outcomes.append("success")
            except services.InsufficientFunds:
                outcomes.append("insufficient")
            finally:
                close_old_connections()

        threads = [threading.Thread(target=withdraw_worker) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
        if any(thread.is_alive() for thread in threads):
            raise RuntimeError("concurrency probe timed out")
        source.refresh_from_db()
        withdrawals = Transactions.objects.filter(account=source, transaction_type="WITHDRAWAL").count()
        if sorted(outcomes) != ["insufficient", "success"] or source.balance != 25 or withdrawals != 1:
            raise RuntimeError(f"unexpected concurrency result: {outcomes}, balance={source.balance}, rows={withdrawals}")
        print("Concurrent withdrawal probe: passed (one success, one insufficient-funds rejection)")
    finally:
        cleanup(customer, [source, destination])
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
