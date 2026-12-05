"""Small read-only local runtime benchmark; not a throughput or load test."""

from __future__ import annotations

import json
import os
import resource
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, str(ROOT))

import django  # noqa: E402

django_start = time.perf_counter()
django.setup()
startup_ms = (time.perf_counter() - django_start) * 1000

from django.contrib.auth import get_user_model  # noqa: E402
from django.conf import settings  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

from banking.accounts.models import Accounts  # noqa: E402
from banking.models import CustomerProfile  # noqa: E402
from rest_framework.authtoken.models import Token  # noqa: E402

settings.ALLOWED_HOSTS = list(settings.ALLOWED_HOSTS) + ["testserver"]


def timed(label, call):
    started = time.perf_counter()
    response = call()
    return label, round((time.perf_counter() - started) * 1000, 2), response.status_code


def main():
    profile = CustomerProfile.objects.select_related("user", "customer").first()
    if profile is None:
        raise RuntimeError("No CustomerProfile exists; initialize demo data first.")
    account = Accounts.objects.filter(customer=profile.customer).first()
    if account is None:
        raise RuntimeError("No demo account exists; initialize demo data first.")
    token = Token.objects.get(user=profile.user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    timings = [
        timed("health_cold", lambda: client.get("/health/")),
        timed("health_warm", lambda: client.get("/health/")),
        timed("account_list", lambda: client.get("/api/accounts/me/")),
        timed("balance", lambda: client.get(f"/api/accounts/{account.account_number}/balance/")),
        timed("transaction_list", lambda: client.get(f"/api/customers/{profile.customer.customer_code}/transactions/")),
    ]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        rss_mb = rss / (1024 * 1024)
    else:
        rss_mb = rss / 1024
    print(json.dumps({
        "scope": "single local Django process; read-only requests",
        "django_setup_ms": round(startup_ms, 2),
        "requests": [{"name": name, "latency_ms": latency, "status": status} for name, latency, status in timings],
        "process_max_rss_mb": round(rss_mb, 2),
        "postgresql_memory_mb": None,
        "production_throughput_claim": False,
    }, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
