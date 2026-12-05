"""Seed deterministic synthetic demo data into the isolated local database."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import stat
import sys
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from pathlib import Path

from dotenv import dotenv_values, load_dotenv


ROOT = Path(__file__).resolve().parents[2]
SEED_FILE = ROOT / "database" / "seeds" / "demo_data.json"
CREDENTIAL_FILE = ROOT / "database" / ".demo_credentials.json"
NAMESPACE = uuid.UUID("8d1f0a30-4f42-4f76-92a9-f0f5f2e2d003")


def load_seed_config() -> dict:
    load_dotenv(ROOT / ".env")
    if not os.getenv("SEED_DB_USER"):
        raise RuntimeError(
            "SEED_DB_USER is required; use a separately authorized local seed role."
        )
    os.environ["DB_USER"] = os.environ["SEED_DB_USER"]
    if os.getenv("SEED_DB_PASSWORD") is not None:
        os.environ["DB_PASSWORD"] = os.environ["SEED_DB_PASSWORD"]
    else:
        os.environ.pop("DB_PASSWORD", None)
    host = os.getenv("DB_HOST", "localhost").lower()
    if host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Refusing a non-local seed database host.")
    if os.getenv("DB_NAME", "bank_sahayak") != "bank_sahayak":
        raise RuntimeError("Refusing to seed a database other than bank_sahayak.")
    return dotenv_values(ROOT / ".env")


load_seed_config()
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.db import transaction  # noqa: E402
from rest_framework.authtoken.models import Token  # noqa: E402

from banking.accounts.models import Accounts  # noqa: E402
from banking.loans.models import Loans  # noqa: E402
from banking.models import CustomerProfile, Customers  # noqa: E402
from banking.service_requests.models import ServiceRequests  # noqa: E402
from banking.transactions.models import Transactions  # noqa: E402


User = get_user_model()
MONEY = Decimal("0.01")
BASE_MOVEMENTS = (
    ("DEPOSIT", Decimal("100.00")),
    ("DEPOSIT", Decimal("250.00")),
    ("DEPOSIT", Decimal("400.00")),
    ("WITHDRAWAL", Decimal("80.00")),
    ("WITHDRAWAL", Decimal("150.00")),
    ("WITHDRAWAL", Decimal("50.00")),
)
ZERO_MOVEMENTS = (
    ("DEPOSIT", Decimal("100.00")),
    ("DEPOSIT", Decimal("50.00")),
    ("DEPOSIT", Decimal("75.00")),
    ("WITHDRAWAL", Decimal("25.00")),
    ("WITHDRAWAL", Decimal("100.00")),
    ("WITHDRAWAL", Decimal("100.00")),
)
TRANSFERS = (
    ("TRF-DEMO-001", "SB100001", "SB100003", Decimal("250.00")),
    ("TRF-DEMO-002", "SB100003", "SB100004", Decimal("75.00")),
    ("TRF-DEMO-003", "SB100002", "SB100009", Decimal("400.00")),
)


def deterministic_id(kind: str, value: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"{kind}:{value}")


def parse_reference_date(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_timezone.utc)
    return parsed.astimezone(dt_timezone.utc)


def expected_transactions(data: dict, reference_date: datetime) -> list[dict]:
    accounts = {row["number"]: row for row in data["accounts"]}
    rows: list[dict] = []
    for index, account in enumerate(data["accounts"]):
        movements = ZERO_MOVEMENTS if account["number"] == "SB100008" else BASE_MOVEMENTS
        for movement_index, (transaction_type, amount) in enumerate(movements):
            occurred_at = reference_date - timedelta(days=60 - index - movement_index * 3)
            rows.append({
                "transaction_id": deterministic_id("transaction", f"{account['number']}:H{movement_index}"),
                "reference_number": f"HIST-{account['number']}-{movement_index + 1:02d}",
                "account": account["number"],
                "transaction_type": transaction_type,
                "amount": amount,
                "description": f"Synthetic historical {transaction_type.lower()}",
                "transaction_status": "SUCCESS",
                "occurred_at": occurred_at,
            })
    for transfer_index, (base, source, destination, amount) in enumerate(TRANSFERS):
        occurred_at = reference_date - timedelta(days=8 - transfer_index)
        rows.extend([
            {
                "transaction_id": deterministic_id("transaction", f"{base}:OUT"),
                "reference_number": f"{base}-OUT",
                "account": source,
                "transaction_type": "TRANSFER_OUT",
                "amount": amount,
                "description": f"Synthetic transfer to {destination}",
                "transaction_status": "SUCCESS",
                "occurred_at": occurred_at,
            },
            {
                "transaction_id": deterministic_id("transaction", f"{base}:IN"),
                "reference_number": f"{base}-IN",
                "account": destination,
                "transaction_type": "TRANSFER_IN",
                "amount": amount,
                "description": f"Synthetic transfer from {source}",
                "transaction_status": "SUCCESS",
                "occurred_at": occurred_at,
            },
        ])
    return rows


def expected_balance(account_number: str, data: dict, transactions: list[dict]) -> Decimal:
    opening = Decimal(next(row["opening_balance"] for row in data["accounts"] if row["number"] == account_number))
    balance = opening
    for row in transactions:
        if row["account"] != account_number:
            continue
        if row["transaction_type"] in {"DEPOSIT", "TRANSFER_IN"}:
            balance += row["amount"]
        else:
            balance -= row["amount"]
    return balance.quantize(MONEY)


def password() -> str:
    return secrets.token_urlsafe(18)


def assert_or_create(model, lookup: dict, defaults: dict, label: str, dry_run: bool):
    existing = model.objects.filter(**lookup).first()
    if existing:
        for key, value in defaults.items():
            if getattr(existing, key) != value:
                raise RuntimeError(f"Conflicting existing {label}: {lookup}")
        return existing, False
    if dry_run:
        return None, True
    return model.objects.create(**lookup, **defaults), True


def credentials(existing: dict) -> dict:
    if CREDENTIAL_FILE.exists():
        return json.loads(CREDENTIAL_FILE.read_text(encoding="utf-8"))
    return existing


def write_credentials(value: dict) -> None:
    CREDENTIAL_FILE.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    CREDENTIAL_FILE.chmod(stat.S_IRUSR | stat.S_IWUSR)


def run(dry_run: bool) -> None:
    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    reference_date = parse_reference_date(
        os.getenv("DEMO_REFERENCE_DATE", data["reference_date"])
    )
    transactions = expected_transactions(data, reference_date)
    customers = {}
    accounts = {}
    created = {"customers": 0, "accounts": 0, "transactions": 0, "loans": 0, "service_requests": 0, "users": 0}
    creds = credentials({"customers": {}, "staff": {}})

    with transaction.atomic():
        for row in data["customers"]:
            customer, was_created = assert_or_create(
                Customers,
                {"customer_code": row["code"]},
                {
                    "customer_id": deterministic_id("customer", row["code"]),
                    "full_name": row["full_name"],
                    "email": row["email"],
                    "phone": row["phone"],
                    "city": row["city"],
                    "customer_status": "ACTIVE",
                    "created_at": reference_date - timedelta(days=180),
                },
                f"customer {row['code']}",
                dry_run,
            )
            customers[row["code"]] = customer
            created["customers"] += int(was_created)

        for row in data["accounts"]:
            expected = {
                "account_id": deterministic_id("account", row["number"]),
                "customer": customers[row["customer"]],
                "account_type": row["type"],
                "balance": expected_balance(row["number"], data, transactions),
                "currency": row["currency"],
                "account_status": row["status"],
                "opened_at": reference_date - timedelta(days=365),
            }
            existing = Accounts.objects.filter(account_number=row["number"]).first()
            if existing:
                if existing.customer_id != expected["customer"].customer_id or existing.account_type != expected["account_type"] or existing.currency != expected["currency"] or existing.account_status != expected["account_status"]:
                    raise RuntimeError(f"Conflicting existing account: {row['number']}")
                was_created = False
                account = existing
            elif dry_run:
                was_created = True
                account = None
            else:
                account = Accounts.objects.create(account_number=row["number"], **expected)
                was_created = True
            accounts[row["number"]] = account
            created["accounts"] += int(was_created)

        if not dry_run:
            for row in transactions:
                account = accounts[row["account"]]
                defaults = {
                    "transaction_id": row["transaction_id"],
                    "account": account,
                    "transaction_type": row["transaction_type"],
                    "amount": row["amount"],
                    "description": row["description"],
                    "transaction_status": row["transaction_status"],
                    "occurred_at": row["occurred_at"],
                }
                existing = Transactions.objects.filter(reference_number=row["reference_number"]).first()
                if existing:
                    comparisons = {
                        "transaction_id": (existing.transaction_id, row["transaction_id"]),
                        "account_id": (existing.account_id, account.account_id),
                        "transaction_type": (existing.transaction_type, row["transaction_type"]),
                        "amount": (existing.amount, row["amount"]),
                        "description": (existing.description, row["description"]),
                        "transaction_status": (existing.transaction_status, row["transaction_status"]),
                        "occurred_at": (existing.occurred_at, row["occurred_at"]),
                    }
                    if any(actual != expected for actual, expected in comparisons.values()):
                        raise RuntimeError(f"Conflicting existing transaction: {row['reference_number']}")
                else:
                    Transactions.objects.create(reference_number=row["reference_number"], **defaults)
                    created["transactions"] += 1
        else:
            created["transactions"] = len(transactions)

        for index, row in enumerate(data["loans"], start=1):
            defaults = {
                "loan_id": deterministic_id("loan", str(index)),
                "customer": customers[row["customer"]],
                "loan_type": row["type"],
                "principal_amount": Decimal(row["principal"]),
                "annual_interest_rate": Decimal(row["rate"]),
                "tenure_months": row["tenure_months"],
                "outstanding_amount": Decimal(row["outstanding"]),
                "loan_status": row["status"],
                "created_at": reference_date - timedelta(days=45 + index),
            }
            if not dry_run:
                existing = Loans.objects.filter(loan_id=defaults["loan_id"]).first()
                if existing:
                    if existing.customer_id != defaults["customer"].customer_id or existing.loan_status != defaults["loan_status"]:
                        raise RuntimeError(f"Conflicting existing loan: {defaults['loan_id']}")
                else:
                    Loans.objects.create(**defaults)
                    created["loans"] += 1
            else:
                created["loans"] += 1

        for index, row in enumerate(data["service_requests"], start=1):
            defaults = {
                "request_id": deterministic_id("service-request", str(index)),
                "customer": customers[row["customer"]],
                "category": row["category"],
                "description": row["description"],
                "priority": row["priority"],
                "status": row["status"],
                "created_at": reference_date - timedelta(days=20 + index),
                "updated_at": reference_date - timedelta(days=20 + index),
            }
            if not dry_run:
                existing = ServiceRequests.objects.filter(ticket_number=row["ticket"]).first()
                if existing:
                    if existing.customer_id != defaults["customer"].customer_id or existing.status != defaults["status"]:
                        raise RuntimeError(f"Conflicting existing service request: {row['ticket']}")
                else:
                    ServiceRequests.objects.create(ticket_number=row["ticket"], **defaults)
                    created["service_requests"] += 1
            else:
                created["service_requests"] += 1

        for row in data["customers"]:
            username = row["code"]
            profile = CustomerProfile.objects.filter(customer=customers[row["code"]]).first() if not dry_run else None
            if profile:
                if profile.user.username != username or profile.user.is_staff or profile.user.is_superuser:
                    raise RuntimeError(f"Conflicting customer login mapping: {username}")
                continue
            if not dry_run and User.objects.filter(username=username).exists():
                raise RuntimeError(f"Username already exists without expected profile: {username}")
            generated = password()
            if not dry_run:
                user = User.objects.create_user(username=username, password=generated)
                CustomerProfile.objects.create(user=user, customer=customers[row["code"]])
                Token.objects.get_or_create(user=user)
                creds["customers"][username] = {"password": generated}
            created["users"] += 1

        staff_name = os.getenv("DEMO_STAFF_USERNAME", "BANK_ADMIN")
        staff = User.objects.filter(username=staff_name).first()
        if staff and not staff.is_staff:
            raise RuntimeError(f"Existing demo staff username is not staff: {staff_name}")
        if not staff:
            generated = password()
            if not dry_run:
                staff = User.objects.create_user(username=staff_name, password=generated, is_staff=True)
                Token.objects.get_or_create(user=staff)
                creds["staff"] = {"username": staff_name, "password": generated}
            created["users"] += 1

    if not dry_run:
        write_credentials(creds)
    print(("DRY RUN: " if dry_run else "Seed complete: ") + json.dumps(created, sort_keys=True))
    if not dry_run:
        print(f"Credentials saved to ignored local file: {CREDENTIAL_FILE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        run(args.dry_run)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
