# Bank Sahayak backend prototype release report

Date: 2026-12-05

Status: `BANKING_BACKEND_PROTOTYPE_READY_WITH_KNOWN_GAPS`

Proposed release: `v0.1.0-prototype`

## Executive summary

The Django backend is frozen for controlled local integration with a separate
FastAPI orchestration application. It remains authoritative for customer
identity, ownership, balances, ledger writes, idempotency, cards,
beneficiaries, loan requests, and service requests. No FastAPI, LLM, STT, TTS,
external-bank, or new banking business functionality was added.

## Implemented feature inventory

- Token-authenticated customer reads for identity, accounts, balances,
  transactions, cards, beneficiaries, loans, and service requests.
- Staff-only deposits; customer-owned withdrawals and transfers.
- Shared idempotency for deposit, withdrawal, transfer, card block, loan
  creation, and service-request creation.
- Customer ownership and cross-customer privacy semantics.
- Internal service authentication for sensitive orchestration routes.
- Masked card/beneficiary responses and protected exact beneficiary resolution.
- Health/readiness endpoints, disabled public registration, and disabled legacy
  Django AI by default.
- OpenAPI artifact and machine-readable agent capability manifest.

Migration state is clean through `banking.0004_bankcard_beneficiary`.
Dependencies are pinned in `requirements.txt`: Django 6.1.2, DRF 3.18.3,
drf-spectacular 0.30.0, LiteLLM 1.111.0, psycopg 3.3.6, and
python-dotenv 1.2.4.

## Internal service authentication

With `REQUIRE_INTERNAL_SERVICE_AUTH=true`, withdrawal, transfer, card block,
loan creation, service-request creation, and beneficiary resolution require
both a valid customer token and `X-BankSahayak-Service-Key`. Missing, invalid,
or unconfigured credentials return 403 with
`INTERNAL_SERVICE_AUTH_REQUIRED`. Constant-time comparison is used; the secret
is not returned, logged, fingerprinted, or documented with a value. Staff
deposit remains `IsAdminUser`-protected and is excluded from the agent.

## Agent manifest and data policy

The complete manifest is [docs/integration/banking_tools.json](integration/banking_tools.json).
Read tools are described for future adapter use. Write tools are mapped but
disabled pending deterministic confirmation. Exact beneficiary destinations,
tokens, passwords, service keys, database credentials, and raw authorization
headers must remain outside model prompts and browser responses. See
[docs/SENSITIVE_DATA_POLICY.md](SENSITIVE_DATA_POLICY.md).

## Loan policy limitation

The current endpoint accepts a customer-supplied annual interest rate, creates
status `PENDING`, and performs no eligibility or approval decision. No trusted
loan product policy exists in this backend, so the future agent must keep loan
creation disabled until an approved deterministic demo policy is supplied.

## Database initialization

`database/scripts/initialize_local.py` is the non-destructive orchestration
entry point. It checks localhost identity, initializes only a compatible
external ledger schema, runs migrations, repeatably seeds demo data/cards/
beneficiaries, verifies them, prepares `bank_sahayak_test`, and migrates the
isolated test database. Development and test administrative roles remain
separate from runtime roles.

## Platform status

macOS Apple Silicon development was verified with Python 3.12.12, local
PostgreSQL, the isolated database, and the complete regression suite. Windows
x64 PowerShell instructions are prepared in [docs/WINDOWS_SETUP.md](WINDOWS_SETUP.md)
but were not executed because the target laptop was unavailable.

## Runtime baseline

Read-only benchmark on the development MacBook, one Django process:

| Measurement | Observed |
| --- | ---: |
| Django setup | 285.25 ms |
| Cold `/health/` | 43.96 ms |
| Warm `/health/` | 0.89 ms |
| Account list | 22.44 ms |
| Balance enquiry | 2.37 ms |
| Transaction list | 4.78 ms |
| Process maximum RSS | 69.77 MB |
| PostgreSQL memory | Not measured |

The earlier ~2-second health measurement was not treated as proof of
LiteLLM causation. After lazy-loading the legacy orchestrator, LiteLLM was
absent from `sys.modules` during disabled startup, cold health measured 43.96
ms, and process RSS measured 69.77 MB. No destructive or load test was run.

Offline verification used a socket guard that rejected every non-localhost
connection, then initialized Django and performed an authenticated balance
read against local PostgreSQL. It passed with HTTP 200 and confirmed that
LiteLLM was not imported. The legacy AI source remains intact and no provider
was activated.

## Swagger UI and API documentation

The existing Swagger UI is the manually inspectable frontend handover:

- [Swagger UI](http://127.0.0.1:8000/api/docs/)
- [OpenAPI JSON](http://127.0.0.1:8000/api/schema/)
- [ReDoc](http://127.0.0.1:8000/api/redoc/)

Start Django locally with `python manage.py runserver 127.0.0.1:8000`, then
open Swagger UI. It includes the authenticated routes, request payloads,
response schemas, pagination, decimal-string fields, idempotency headers, and
the internal service-authentication header for protected integration routes.

## Final verification

- Isolated Django suite: **48/48 passed** (39 prior regression tests + 9
  service-authentication tests).
- Banking operation checks: **12/12 passed**.
- Financial integrity probes: passed.
- Idempotency integrity probes: passed.
- Card/beneficiary integrity probes: passed.
- Loan/service concurrency and rollback probes: passed.
- Schema verification: passed.
- Synthetic demo verification: passed.
- Feature dataset verification: passed.
- `pip check`: passed.
- OpenAPI generation/validation: passed with zero warnings/errors.
- Django check and migration consistency: passed.
- `git diff --check`: passed.
- Deployment check: intentionally retains localhost development warnings for
  console email, HTTPS, secure cookies, HSTS, and debug configuration.

## Development data preservation

Verified counts remain: 5 customers, 9 accounts, 60 transactions, 5 loans, 5
service requests, 5 customer profiles, 6 users, 6 tokens, 8 cards, and 10
beneficiaries. Existing demo credentials, balances, card states, beneficiary
states, and idempotency records were not reset or rotated. Previously recorded
sanitized hashes for accounts, transactions, profiles, and users remain the
baseline comparison values.

| Dataset | Sanitized SHA-256 |
| --- | --- |
| Accounts | `c462ff3a35e14b95ffd3a3f7b835afb8ecdd1ee9727ec3b3b9310e4217b12293` |
| Transactions | `b9334ec216d8132cf5fafdbd7423b98e7173a6c41d37e1297a4b15e1349758f1` |
| Customer profiles | `6f44b3e7804470971cc21692e682a5911854990ae1afc4d7ec87db5fd0b1b231` |
| Users | `642cca18d0dcb0fa21fd888df0eea2f4055fcf6768a1afe9f1bf4a09125e3a18` |

## Working tree and proposed Git commands

The working tree contains the prior implementation history plus the BS-BE-010
changes and remains intentionally uncommitted. No commit, push, or tag was
created. After review, the proposed commands are:

```bash
git add .env.example README.md AGENT.md DOCUMENTATION.md banking config database docs requirements.txt
git diff --cached --check
git commit -m "Freeze Bank Sahayak backend prototype release"
git tag -a v0.1.0-prototype -m "Bank Sahayak backend prototype release"
```

Do not stage `.env`, `.venv`, `database/.demo_credentials.json`, passwords,
database dumps, or generated sensitive data.

## Recommended next task

Begin the separate FastAPI orchestration task with read-only identity, account,
balance, transaction, card, beneficiary, loan, and service-request tools. Keep
all sensitive writes disabled until deterministic confirmation, service-secret
handling, and tool-output policy tests are implemented there.
