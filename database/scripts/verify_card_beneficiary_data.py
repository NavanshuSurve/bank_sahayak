"""Read-only verification for additive card and beneficiary fixtures."""

import json
import os
import sys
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

from banking.models import BankCard, Beneficiary  # noqa: E402


def main():
    counts = {"cards": BankCard.objects.count(), "beneficiaries": Beneficiary.objects.count()}
    if counts != {"cards": 8, "beneficiaries": 10}:
        raise RuntimeError(f"unexpected feature counts: {counts}")
    if BankCard.objects.filter(status="BLOCKED").count() < 1:
        raise RuntimeError("blocked card fixture missing")
    if Beneficiary.objects.filter(display_name="Rahul Verma").count() < 2:
        raise RuntimeError("duplicate beneficiary-name fixture missing")
    print("Card/beneficiary dataset verified:", json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
