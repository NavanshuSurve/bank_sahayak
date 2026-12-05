"""Add deterministic synthetic cards and beneficiaries without touching ledger data."""

from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
if not os.getenv("SEED_DB_USER"):
    raise RuntimeError("SEED_DB_USER is required; use a separately authorized local seed role.")
os.environ["DB_USER"] = os.environ["SEED_DB_USER"]
if os.getenv("SEED_DB_PASSWORD") is not None:
    os.environ["DB_PASSWORD"] = os.environ["SEED_DB_PASSWORD"]
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, str(ROOT))

import django  # noqa: E402

django.setup()

from django.db import transaction  # noqa: E402

from banking.accounts.models import Accounts  # noqa: E402
from banking.models import BankCard, Beneficiary, Customers  # noqa: E402

NAMESPACE = uuid.UUID("f0cbd4b5-c32c-46e5-9b26-0a1f81b3d4f7")
REFERENCE_DATE = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)

CARDS = [
    ("CUST001", "SB100001", "0001", "Primary debit", "ACTIVE", None, None),
    ("CUST001", "SB100002", "0002", "Current account debit", "ACTIVE", None, None),
    ("CUST001", "SB100002", "0003", "Travel debit", "ACTIVE", None, None),
    ("CUST002", "SB100003", "0001", "Savings debit", "ACTIVE", None, None),
    ("CUST002", "SB100004", "0004", "Daily debit", "ACTIVE", None, None),
    ("CUST003", "SB100005", "0005", "Primary debit", "BLOCKED", "LOST", 30),
    ("CUST004", "SB100006", "0006", "Dollar debit", "ACTIVE", None, None),
    ("CUST004", "SB100007", "0007", "Inactive-account debit", "ACTIVE", None, None),
]

BENEFICIARIES = [
    ("CUST001", "SB100003", "Rahul Verma", "rahul", "ACTIVE"),
    ("CUST001", "SB100004", "Rahul Verma", "rahul-alt", "ACTIVE"),
    ("CUST001", "SB100005", "Savings Goal", "goal", "ACTIVE"),
    ("CUST002", "SB100004", "Priya Singh", "priya", "ACTIVE"),
    ("CUST002", "SB100005", "Priya Singh", "priya-alt", "ACTIVE"),
    ("CUST003", "SB100001", "Aarav Sharma", "aarav", "ACTIVE"),
    ("CUST003", "SB100002", "Old Beneficiary", "old", "INACTIVE"),
    ("CUST004", "SB100006", "Dollar Reserve", "usd", "ACTIVE"),
    ("CUST004", "SB100007", "Inactive Branch", "branch", "ACTIVE"),
    ("CUST005", "SB100001", "Aarav Sharma", "family", "ACTIVE"),
]


def deterministic_id(kind, value):
    return uuid.uuid5(NAMESPACE, f"{kind}:{value}")


def lookup():
    customers = {row.customer_code: row for row in Customers.objects.all()}
    accounts = {row.account_number: row for row in Accounts.objects.select_related("customer").all()}
    for code, account, *_ in CARDS:
        if code not in customers or account not in accounts:
            raise RuntimeError(f"Required existing fixture is missing: {code}/{account}")
    for code, account, *_ in BENEFICIARIES:
        if code not in customers or account not in accounts:
            raise RuntimeError(f"Required existing fixture is missing: {code}/{account}")
    return customers, accounts


def seed():
    customers, accounts = lookup()
    created_cards = created_beneficiaries = 0
    with transaction.atomic():
        for owner_code, account_number, last_four, label, desired_status, reason, blocked_days in CARDS:
            card_id = deterministic_id("card", f"{owner_code}:{account_number}:{label}")
            existing = BankCard.objects.filter(card_id=card_id).first()
            account = accounts[account_number]
            if existing:
                if existing.account_id != account.account_id or existing.card_label != label or existing.card_last_four != last_four:
                    raise RuntimeError(f"Conflicting existing card fixture: {card_id}")
                continue
            blocked_at = REFERENCE_DATE - timedelta(days=blocked_days) if blocked_days else None
            BankCard.objects.create(
                card_id=card_id, account=account, card_last_four=last_four,
                card_label=label, card_type="DEBIT", status=desired_status,
                issued_at=REFERENCE_DATE, blocked_at=blocked_at, block_reason=reason,
            )
            created_cards += 1

        for owner_code, account_number, display_name, nickname, desired_status in BENEFICIARIES:
            beneficiary_id = deterministic_id("beneficiary", f"{owner_code}:{account_number}")
            existing = Beneficiary.objects.filter(beneficiary_id=beneficiary_id).first()
            owner = customers[owner_code]
            account = accounts[account_number]
            if existing:
                if existing.owner_customer_id != owner.customer_id or existing.destination_account_id != account.account_id:
                    raise RuntimeError(f"Conflicting existing beneficiary fixture: {beneficiary_id}")
                continue
            Beneficiary.objects.create(
                beneficiary_id=beneficiary_id, owner_customer=owner,
                destination_account=account, display_name=display_name,
                nickname=nickname, status=desired_status,
            )
            created_beneficiaries += 1
    print(json.dumps({
        "created_cards": created_cards,
        "created_beneficiaries": created_beneficiaries,
        "total_cards": BankCard.objects.count(),
        "total_beneficiaries": Beneficiary.objects.count(),
    }, sort_keys=True))


if __name__ == "__main__":
    try:
        seed()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
