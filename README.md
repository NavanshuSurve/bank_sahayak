# Bank Sahayak API

Django REST API for customer banking data with token authentication.

> Full team reference — setup, architecture, data model, every endpoint, money
> movement rules, the AI assistant, testing, and troubleshooting — lives in
> [DOCUMENTATION.md](DOCUMENTATION.md).

The complete upgrade summary from the original backend is available in
[BACKEND_CHANGES.md](BACKEND_CHANGES.md).

## Money movement endpoints

All mutation endpoints require an `Idempotency-Key` header. Reusing the same
key for the same operation replays the original response instead of moving
money twice. Keys are scoped per user.

| Method | Endpoint                                     | Who                           | Body                                                              |
| ------ | -------------------------------------------- | ----------------------------- | ----------------------------------------------------------------- |
| POST   | `/api/accounts/<account_number>/deposit/`  | Staff admin only              | `{"amount": "100.00", "description": "Cash deposit"}`           |
| POST   | `/api/accounts/<account_number>/withdraw/` | Customer (own account only)   | `{"amount": "50.00", "description": "ATM"}`                     |
| POST   | `/api/accounts/<account_number>/transfer/` | Customer (own source account) | `{"destination_account_number": "SB100002", "amount": "25.00"}` |

Example request:

```http
POST /api/accounts/SB100001/withdraw/ HTTP/1.1
Authorization: Token <token>
Idempotency-Key: 7f3c9a21-withdrawal-001
Content-Type: application/json

{"amount": "50.00"}
```

A transfer writes two linked transactions (`TRANSFER_OUT` on the source and
`TRANSFER_IN` on any destination account in the system). Only active accounts
are eligible, currencies must match for transfers, and withdrawals/transfers
are rejected when funds are insufficient.

Sensitive orchestration mutations additionally require
`X-BankSahayak-Service-Key` when `REQUIRE_INTERNAL_SERVICE_AUTH=true`. This
secret is for the trusted FastAPI adapter only; browsers and models must never
receive it. Customer token authentication and ownership checks remain required.

## Account read endpoints

| Method | Endpoint                                | Who      | Purpose                     |
| ------ | --------------------------------------- | -------- | --------------------------- |
| GET    | `/api/accounts/me/`                     | Customer | List of the user's accounts |
| GET    | `/api/accounts/{account_number}/`       | Customer | Individual account details  |
| GET    | `/api/accounts/{account_number}/balance/` | Customer | Current account balance    |

## Transaction read endpoints (no CRUD)

- `GET /api/customers/<customer_code>/transactions/` — supports filters:
  `transaction_type`, `transaction_status`, `account_number`, `date_from`,
  `date_to`, `min_amount`, `max_amount`.
- `GET /api/transactions/<reference_number>/` — detail. Customers see only
  their own transactions; staff can view any.

Transaction, loan, and service-request history is returned as
`{count,next,previous,results}` with a default page size of 20 and maximum of
100. Monetary values are canonical decimal strings such as `"5220.00"`.

## Health and readiness

- `GET /health/` — public process liveness.
- `GET /ready/` — public PostgreSQL and ledger-table readiness; returns 503 when
  dependencies are unavailable.

API errors use machine-readable `code`, `detail`, and optional `errors` fields.
See [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md) and
[docs/AGENT_INTEGRATION_GUIDE.md](docs/AGENT_INTEGRATION_GUIDE.md).

The interactive API handover is available locally at
[Swagger UI](http://127.0.0.1:8000/api/docs/), with the raw
[OpenAPI schema](http://127.0.0.1:8000/api/schema/) and
[ReDoc](http://127.0.0.1:8000/api/redoc/).

## Loan and service request creation

| Method | Endpoint                  | Who      | Purpose                                    |
| ------ | ------------------------- | -------- | ------------------------------------------ |
| POST   | `/api/loans/`             | Customer | Create a loan request; status is `PENDING` |
| POST   | `/api/service-requests/`  | Customer | Create a service request; status is `OPEN` and a `ticket_number` is generated |

Both endpoints resolve the customer from the authenticated user and return
`201` with the created record.

Loan and service-request creation require an `Idempotency-Key`; exact retries
return the original record, while changed parameters return a conflict. Read
details are available at `/api/loans/{loan_id}/` and
`/api/service-requests/{ticket_number}/`. Loan requests remain `PENDING` and
service requests remain `OPEN`; approval and support workflows are outside the
prototype.

## Cards and beneficiaries

Customers can retrieve masked cards through `/api/cards/me/` and block an
owned card through `/api/cards/{card_id}/block/` with an idempotency key and an
approved reason. Blocking is terminal in this prototype. Beneficiaries are
retrieved through `/api/beneficiaries/me/`; name search is deterministic and
ambiguous matches are never auto-selected. The sensitive `/resolve/` endpoint
returns an exact destination account only for an authenticated owner and must
remain server-side in the future orchestration layer.

## Setup

```bash
# activate the project's .venv first
cp .env.example .env
# Set DJANGO_SECRET_KEY, BANK_SAHAYAK_SERVICE_KEY, and local DB credentials.
python database/scripts/initialize_local.py
python manage.py runserver 127.0.0.1:8000
```

The consolidated initialization workflow is non-destructive and prepares both
the development and isolated test databases. See
[docs/BACKEND_SETUP_GUIDE.md](docs/BACKEND_SETUP_GUIDE.md) and
[docs/INTERNAL_SERVICE_AUTH.md](docs/INTERNAL_SERVICE_AUTH.md).

The banking ledger tables (`customers`, `accounts`, `transactions`, `loans`,
`service_requests`) are owned externally (`managed = False`), so their schema
is not created by Django migrations.

For the isolated test environment:

```bash
TEST_DB_ADMIN_USER="$(id -un)" python database/scripts/prepare_test_database.py
DJANGO_SETTINGS_MODULE=config.test_settings TEST_DB_NAME=bank_sahayak_test \
  python manage.py test
DB_NAME=bank_sahayak_test python manage.py verify_operations
TEST_DB_ADMIN_USER="$(id -un)" python database/scripts/verify_idempotency_integrity.py
```

The local prototype defaults to `DJANGO_DEBUG=false`,
`ALLOW_PUBLIC_REGISTRATION=false`, and `ENABLE_LEGACY_AI=false`. Never expose
the local debug configuration beyond localhost.
