"""Read-only verification for the deterministic synthetic demo dataset."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from seed_demo_data import (
    ROOT,
    expected_balance,
    expected_transactions,
    load_seed_config,
    parse_reference_date,
)

load_seed_config()

from django.contrib.auth import get_user_model  # noqa: E402
from django.db.models import Count  # noqa: E402
from rest_framework.authtoken.models import Token  # noqa: E402

from banking.accounts.models import Accounts  # noqa: E402
from banking.loans.models import Loans  # noqa: E402
from banking.models import CustomerProfile, Customers  # noqa: E402
from banking.service_requests.models import ServiceRequests  # noqa: E402
from banking.transactions.models import Transactions  # noqa: E402


def main() -> int:
    data = json.loads((ROOT / "database" / "seeds" / "demo_data.json").read_text())
    reference_date = parse_reference_date(os.getenv("DEMO_REFERENCE_DATE", data["reference_date"]))
    expected = expected_transactions(data, reference_date)
    errors: list[str] = []

    counts = {
        "customers": Customers.objects.count(),
        "accounts": Accounts.objects.count(),
        "transactions": Transactions.objects.count(),
        "loans": Loans.objects.count(),
        "service_requests": ServiceRequests.objects.count(),
        "customer_profiles": CustomerProfile.objects.count(),
        "users": get_user_model().objects.count(),
        "tokens": Token.objects.count(),
    }
    expected_counts = {
        "customers": 5,
        "accounts": 9,
        "transactions": 60,
        "loans": 5,
        "service_requests": 5,
        "customer_profiles": 5,
        "users": 6,
        "tokens": 6,
    }
    for name, value in expected_counts.items():
        if counts[name] != value:
            errors.append(f"{name}: expected {value}, got {counts[name]}")

    for row in data["accounts"]:
        account = Accounts.objects.filter(account_number=row["number"]).first()
        if account is None:
            errors.append(f"missing account {row['number']}")
            continue
        expected_value = expected_balance(row["number"], data, expected)
        if account.balance != expected_value:
            errors.append(f"balance mismatch {row['number']}: expected {expected_value}, got {account.balance}")

    for row in expected:
        txn = Transactions.objects.filter(reference_number=row["reference_number"]).first()
        if txn is None:
            errors.append(f"missing transaction {row['reference_number']}")
            continue
        if txn.amount != row["amount"] or txn.transaction_type != row["transaction_type"] or txn.transaction_status != "SUCCESS":
            errors.append(f"transaction mismatch {row['reference_number']}")

    for base, source, destination, amount in [
        ("TRF-DEMO-001", "SB100001", "SB100003", "250.00"),
        ("TRF-DEMO-002", "SB100003", "SB100004", "75.00"),
        ("TRF-DEMO-003", "SB100002", "SB100009", "400.00"),
    ]:
        outgoing = Transactions.objects.filter(reference_number=f"{base}-OUT").first()
        incoming = Transactions.objects.filter(reference_number=f"{base}-IN").first()
        if outgoing is None or incoming is None:
            errors.append(f"transfer pair missing {base}")
            continue
        if outgoing.account.account_number != source or incoming.account.account_number != destination or outgoing.amount != incoming.amount:
            errors.append(f"transfer pair mismatch {base}")

    staff = get_user_model().objects.filter(username=os.getenv("DEMO_STAFF_USERNAME", "BANK_ADMIN")).first()
    if staff is None or not staff.is_staff or staff.is_superuser:
        errors.append("staff account missing or has unexpected permissions")

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print("Synthetic dataset verified:", json.dumps(counts, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
