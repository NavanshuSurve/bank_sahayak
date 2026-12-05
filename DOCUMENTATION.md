# Bank Sahayak — Team Documentation

Complete reference for developers working on the Bank Sahayak project. It covers
architecture, setup, configuration, the data model, every API endpoint, money
movement rules, the AI assistant, testing, troubleshooting, and known gaps.

For the frozen prototype handover, start with
[docs/BACKEND_RELEASE_REPORT.md](docs/BACKEND_RELEASE_REPORT.md),
[docs/BACKEND_SETUP_GUIDE.md](docs/BACKEND_SETUP_GUIDE.md), and
[docs/INTERNAL_SERVICE_AUTH.md](docs/INTERNAL_SERVICE_AUTH.md). The future
FastAPI adapter's backend capability manifest is
[docs/integration/banking_tools.json](docs/integration/banking_tools.json).

If you only read one section before your first commit, read
[Project conventions](#15-project-conventions) and
[Known gaps & gotchas](#14-known-gaps--gotchas).

---

## Table of contents

1. [What this project is](#1-what-this-project-is)
2. [Tech stack](#2-tech-stack)
3. [Architecture](#3-architecture)
4. [Repository structure](#4-repository-structure)
5. [Getting started](#5-getting-started)
6. [Configuration reference](#6-configuration-reference)
7. [Data model](#7-data-model)
8. [Authentication & authorization](#8-authentication--authorization)
9. [API reference](#9-api-reference)
10. [Money movement rules](#10-money-movement-rules)
11. [Idempotency](#11-idempotency)
12. [AI assistant](#12-ai-assistant)
13. [Management commands](#13-management-commands)
14. [Testing](#14-testing)
15. [Project conventions](#15-project-conventions)
16. [Troubleshooting](#16-troubleshooting)
17. [Known gaps & gotchas](#17-known-gaps--gotchas)
18. [Glossary](#18-glossary)

---

## 1. What this project is

**Bank Sahayak** is a Django REST Framework backend for a retail banking system.

It provides:

- Token-authenticated customer and staff logins.
- Read access to customers, accounts, balances, transactions, loans, and service
  requests.
- **Money movement**: admin deposits, customer withdrawals, and customer
  transfers — with row locking, atomic transactions, and idempotency.
- Creation of **loan requests** and **service requests**.
- An **AI banking assistant** (`/api/ai/chat/`) that answers customer questions
  by calling a small, read-only set of server-controlled tools via an LLM.
- Auto-generated OpenAPI docs via drf-spectacular (Swagger UI and ReDoc).

There is **no frontend** in this repository. It is an API-only Django project.

### Important architectural fact: the ledger is externally owned

The core banking tables — `customers`, `accounts`, `transactions`, `loans`,
`service_requests` — are Django models with `managed = False`. **Django does not
create, alter, or migrate these tables.** They are owned by an external system.
This drives many design decisions:

- `python manage.py migrate` only creates Django-owned tables
  (`CustomerProfile`, `IdempotencyRecord`, auth tables, etc.).
- The database must already contain the ledger schema and data.
- The test strategy avoids Django's normal test database (see [Testing](#14-testing)).

Only these project tables are Django-managed:

| Table | Model | Purpose |
| --- | --- | --- |
| `banking_customerprofile` | `CustomerProfile` | Links a Django login to a banking customer |
| `banking_idempotencyrecord` | `IdempotencyRecord` | Replays money-movement responses |

---

## 2. Tech stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.13.1 (Django 6 requires Python 3.12+) |
| Framework | Django 6.1.2 |
| API | Django REST Framework 3.18.3 |
| Auth | DRF TokenAuthentication (+ SessionAuthentication) |
| Database | PostgreSQL via `psycopg` 3.3.6 |
| API schema | drf-spectacular 0.30.0 (OpenAPI 3, Swagger UI, ReDoc) |
| AI | `litellm` 1.111.0 (provider-agnostic LLM client) |
| Config | `python-dotenv` 1.2.4 |

> **There is no `requirements.txt`, `pyproject.toml`, or lockfile in the repo.**
> The installed environment is the source of truth. If you set the project up
> fresh, install at least:
>
> ```bash
> pip install "Django==6.1.2" "djangorestframework==3.18.3" \
>   "drf-spectacular==0.30.0" "litellm==1.111.0" \
>   "psycopg[binary]==3.3.6" "python-dotenv==1.2.4"
> ```
>
> Consider adding a `requirements.txt` (see [Known gaps](#17-known-gaps--gotchas)).

---

## 3. Architecture

### Request flow

```
Client
  │  Authorization: Token <key>
  ▼
config/urls.py ──► banking/urls.py ──► banking.<feature>.urls
  │                                   └─► views (thin, DRF function views)
  │                                        ├─ serializers/operation_serializers (validation)
  │                                        └─ services.py (business logic, atomic)
  │                                             └─ models (external ledger tables)
  ├─► ai/urls.py ──► ai/views.py ──► orchestrator ──► litellm ──► LLM provider
  │                                     └─► ai/tools/executor ──► ai/tools/registry
  │                                           └─► banking services (read-only)
  └─► drf-spectacular schema / swagger / redoc
```

### Layering rules used in this codebase

- **Views** are thin: authenticate, resolve the linked customer, validate input,
  call a service, shape the HTTP response.
- **Serializers** validate and serialize. `operation_serializers.py` holds
  request/result/filter serializers for money movement.
- **Services** hold business logic. Money movement services are
  `@transaction.atomic` and use `select_for_update`.
- **Models** map to database tables. Feature models live in subpackages
  (`banking/accounts/models.py`, etc.) and are imported in `banking/apps.py`
  `ready()` so Django registers them.
- **`banking/common.py`** centralizes "who is the logged-in customer?" and
  ownership checks.
- **`banking/idempotency.py`** is a reusable wrapper for mutation endpoints.

### Django apps

| App | Responsibility |
| --- | --- |
| `banking` | All banking domain models, auth, money movement, read APIs |
| `banking.accounts` | Accounts model + read/write endpoints |
| `banking.transactions` | Transactions model + read endpoints |
| `banking.loans` | Loans model + read/create endpoints |
| `banking.service_requests` | Service requests model + read/create endpoints |
| `ai` | AI chat endpoint, orchestrator, LLM client, tools |

---

## 4. Repository structure

```
bank_sahayak/
├── manage.py
├── README.md                     # Short quick-start (partially outdated — see §17)
├── DOCUMENTATION.md              # This file
├── .env                          # Local secrets — gitignored, never commit
├── passwords.txt                 # Local demo credentials — gitignored, never commit
├── .gitignore
├── config/
│   ├── settings.py               # Project settings, DB, DRF, AI config
│   ├── urls.py                   # Root URL routing + docs
│   ├── asgi.py
│   └── wsgi.py
├── banking/
│   ├── apps.py                   # Imports feature model modules in ready()
│   ├── models.py                 # Customers, CustomerProfile, IdempotencyRecord
│   ├── common.py                 # get_linked_customer, check_customer_access
│   ├── idempotency.py            # run_idempotent wrapper
│   ├── services.py               # deposit / withdraw / transfer + errors
│   ├── operation_serializers.py  # Money-movement + transaction serializers
│   ├── auth_views.py             # register, login, me
│   ├── auth_serializers.py       # registration/login validation
│   ├── urls.py                   # /api/ routes
│   ├── admin.py                  # (empty)
│   ├── tests.py                  # (empty)
│   ├── operation_tests.py        # Money-movement test suite (rollback-based)
│   ├── migrations/
│   │   ├── 0001_initial.py       # Unmanaged ledger model state
│   │   └── 0002_idempotencyrecord.py
│   ├── management/commands/
│   │   ├── create_deposit_admin.py
│   │   ├── create_demo_logins.py
│   │   └── verify_operations.py
│   ├── accounts/
│   │   ├── models.py             # Accounts (unmanaged)
│   │   ├── serializers.py
│   │   ├── services.py           # get_customer_accounts, get_account_by_number
│   │   ├── urls.py
│   │   └── views.py
│   ├── transactions/
│   │   ├── models.py             # Transactions (unmanaged)
│   │   ├── serializers.py
│   │   ├── services.py           # filtering + detail lookup
│   │   ├── urls.py
│   │   └── views.py
│   ├── loans/
│   │   ├── models.py             # Loans (unmanaged)
│   │   ├── serializers.py
│   │   ├── services.py
│   │   ├── urls.py
│   │   └── views.py
│   └── service_requests/
│       ├── models.py             # ServiceRequests (unmanaged)
│       ├── serializers.py
│       ├── services.py
│       ├── urls.py
│       └── views.py
└── ai/
    ├── views.py                  # POST /api/ai/chat/
    ├── serializers.py            # ChatRequest/ChatResponse
    ├── orchestrator.py           # Tool-calling loop
    ├── services.py               # litellm wrapper
    ├── prompts.py                # SYSTEM_PROMPT (security rules)
    ├── exceptions.py             # AIServiceError, ToolExecutionError
    ├── throttles.py              # AIChatThrottle (scope ai_chat)
    ├── urls.py
    ├── models.py                 # (empty)
    ├── admin.py                  # (empty)
    ├── tests.py                  # (empty)
    └── tools/
        ├── registry.py           # TOOL_REGISTRY + get_tool_definitions
        ├── executor.py           # Validate + execute a tool call
        ├── accounts.py           # get_accounts
        ├── cards.py              # get_cards
        ├── beneficiaries.py      # get_beneficiaries
        ├── transactions.py       # get_transactions, get_transaction_details
        ├── loans.py              # get_loans
        └── service_requests.py   # get_service_requests
```

---

## 5. Getting started

### Prerequisites

- Python 3.12+ (project was built with 3.13.1)
- PostgreSQL (the project is configured for PostgreSQL, not SQLite)
- An existing **Bank Sahayak ledger database**: the unmanaged tables and their
  data must already exist (see [Data model](#7-data-model))
- Optional: an LLM API key for the AI assistant

### 1. Create and activate a virtual environment

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# Windows cmd
.venv\Scripts\activate.bat
# macOS/Linux
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install "Django==6.1.2" "djangorestframework==3.18.3" \
  "drf-spectacular==0.30.0" "litellm==1.111.0" \
  "psycopg[binary]==3.3.6" "python-dotenv==1.2.4"
```

### 3. Configure `.env`

Copy the variable names from §6 into a local `.env` at the repo root. At minimum:

```dotenv
DB_NAME=bank_sahayak
DB_USER=postgres
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5432
```

Add AI settings if you need the assistant:

```dotenv
AI_PROVIDER=openai
AI_MODEL=gpt-4o-mini
AI_API_KEY=sk-...
```

`.env` is gitignored. Never commit it.

### 4. Apply Django migrations

```bash
python manage.py migrate
```

This creates Django-owned tables. Because the ledger models are `managed = False`,
migrations only record their state and **do not create the banking tables**.

### 5. Provision ledger data (external)

If your database already has the ledger schema and seed data, skip this. If not,
you need the external DDL/data (see the reference DDL in §7). Ask the team for
the canonical schema — the DDL there is inferred from the models, not exported
from the owning system.

### 6. Create staff/admin login for deposits

```bash
python manage.py create_deposit_admin
```

- Default username: `BANK_ADMIN` (override with `--username`, or
  `DEPOSIT_ADMIN_USERNAME`).
- Password: `DEPOSIT_ADMIN_PASSWORD` env var, otherwise a random 20-char password
  printed **once**.
- If the user exists but is not staff, it promotes them.

### 7. Create demo customer logins (optional)

```bash
python manage.py create_demo_logins
```

- Creates one Django user per row in `customers`, username = `customer_code`.
- Skips customers that already have a `CustomerProfile`.
- Prints generated passwords **once** for newly created logins.
- Fails if a username already exists but is not linked to that customer.

### 8. Verify money movement

```bash
python manage.py verify_operations
```

Runs the money-movement suite against the **real configured database** inside a
transaction that is always rolled back. See [Testing](#14-testing).

### 9. Run the server

```bash
python manage.py runserver
```

Base URL: `http://127.0.0.1:8000`

### 10. Open the API docs

- Swagger UI: `http://127.0.0.1:8000/api/docs/`
- ReDoc: `http://127.0.0.1:8000/api/redoc/`
- Raw OpenAPI schema: `http://127.0.0.1:8000/api/schema/`
- Django admin: `http://127.0.0.1:8000/admin/`
- DRF browsable login/logout: `http://127.0.0.1:8000/api-auth/`

### Quick smoke test

```bash
# 1. Login (demo login created by create_demo_logins)
curl -X POST http://127.0.0.1:8000/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username":"SB100001","password":"<password>"}'

# 2. Use the returned token
curl http://127.0.0.1:8000/api/accounts/me/ \
  -H "Authorization: Token <token>"

# 3. Withdraw (idempotency header required)
curl -X POST http://127.0.0.1:8000/api/accounts/SB100001/withdraw/ \
  -H "Authorization: Token <token>" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-withdraw-001" \
  -d '{"amount":"10.00","description":"smoke test"}'
```

---

## 6. Configuration reference

Settings live in `config/settings.py` and load `.env` via `python-dotenv`.

### Environment variables

| Variable | Default | Read by | Purpose |
| --- | --- | --- | --- |
| `DB_NAME` | `bank_sahayak` | settings | PostgreSQL database name |
| `DB_USER` | `postgres` | settings | PostgreSQL user |
| `DB_PASSWORD` | *(none)* | settings | PostgreSQL password — required |
| `DB_HOST` | `localhost` | settings | PostgreSQL host |
| `DB_PORT` | `5432` | settings | PostgreSQL port |
| `AI_PROVIDER` | `openai` | settings | litellm provider prefix |
| `AI_MODEL` | `gpt-4o-mini` | settings | Model name |
| `AI_API_KEY` | *(none)* | settings | Provider API key |
| `AI_API_BASE` | *(none)* | settings | Optional custom/OpenAI-compatible base URL |
| `AI_TIMEOUT` | `30` | settings | LLM request timeout (seconds, int) |
| `AI_MAX_TOKENS` | `1024` | settings | Max completion tokens |
| `AI_TEMPERATURE` | `0.2` | settings | Sampling temperature (float) |
| `AI_MAX_TOOL_ROUNDS` | `3` | settings | Max tool-calling rounds |
| `AI_MAX_TOOL_CALLS` | `5` | settings | Max total tool calls per chat |
| `LITELLM_LOCAL_MODEL_COST_MAP` | *(none)* | litellm | Set to `True` to avoid litellm's remote cost map fetch |
| `DEPOSIT_ADMIN_USERNAME` | `BANK_ADMIN` | management command | Default admin username |
| `DEPOSIT_ADMIN_PASSWORD` | *(random)* | management command | Fixed admin password instead of random |

The LLM model passed to litellm is `f"{AI_PROVIDER}/{AI_MODEL}"`, e.g.
`openai/gpt-4o-mini`, `groq/llama-3.1-70b-versatile`, `azure/<deployment>`.

### Key Django settings

| Setting | Value | Note |
| --- | --- | --- |
| `DEBUG` | `True` | Hard-coded; must be changed for production |
| `SECRET_KEY` | Hard-coded | Must move to env before production |
| `ALLOWED_HOSTS` | `[]` | Empty; works locally under `DEBUG=True` only |
| `TIME_ZONE` | `UTC` | All timestamps serialized in UTC |
| `USE_TZ` | `True` | |
| Default auth | `IsAuthenticated` | Every endpoint requires auth unless overridden |
| Auth classes | Session + Token | Token is the intended API auth |
| Schema | `drf_spectacular.openapi.AutoSchema` | |
| Throttle | `ai_chat: 20/min` | Only the AI chat endpoint is throttled |
| Email backend | Console | No real email is sent |

---

## 7. Data model

### Entity relationships

```
Django auth User 1───1 CustomerProfile 1───1 Customers
                                              │
                    ┌──────────────┬──────────┼──────────────┐
                    ▼              ▼          ▼              ▼
                 Accounts      Loans   ServiceRequests  (Transactions
                    │                                    via accounts)
                    ▼
               Transactions
```

- `CustomerProfile` links exactly one Django `User` to exactly one `Customers`
  row. A customer can have at most one login; a login can map to at most one
  customer.
- `Accounts.customer` → `Customers` (many accounts per customer).
- `Transactions.account` → `Accounts` (many transactions per account).
- `Loans.customer` → `Customers`.
- `ServiceRequests.customer` → `Customers`.

### Django-managed tables

#### `CustomerProfile`

| Field | Type | Notes |
| --- | --- | --- |
| `id` | bigint PK | auto |
| `user_id` | FK → auth_user | one-to-one, cascade delete |
| `customer_id` | FK → customers | one-to-one, `PROTECT` |

Created by registration or `create_demo_logins`. This profile is what
`get_linked_customer()` resolves.

#### `IdempotencyRecord`

| Field | Type | Notes |
| --- | --- | --- |
| `id` | bigint PK | auto |
| `user_id` | FK → auth_user | cascade delete |
| `key` | varchar(255) | client `Idempotency-Key` |
| `operation` | varchar(32) | `deposit`, `withdrawal`, `transfer` |
| `response_status` | smallint, null | Stored HTTP status |
| `response_data` | JSON, null | Stored response body |
| `created_at` | timestamptz | auto |

Unique constraint: `(user_id, key)`. Rows never expire (see §17).

### External/unmanaged tables

These are declared in Django so it can read/write them, but `managed = False`.

#### `customers`

| Field | Type | Notes |
| --- | --- | --- |
| `customer_id` | UUID PK | |
| `customer_code` | varchar(20) unique | e.g. `SB100001`; demo username |
| `full_name` | varchar(100) | |
| `email` | varchar(150) unique, null | |
| `phone` | varchar(20), null | |
| `city` | varchar(80), null | |
| `customer_status` | varchar(20) | e.g. `ACTIVE` |
| `created_at` | timestamptz | |

#### `accounts`

| Field | Type | Notes |
| --- | --- | --- |
| `account_id` | UUID PK | |
| `account_number` | varchar(24) unique | e.g. `SB100001` |
| `customer_id` | UUID FK → customers | |
| `account_type` | varchar(20) | e.g. `SAVINGS` |
| `balance` | numeric(14,2) | |
| `currency` | varchar(3) | e.g. `INR` |
| `account_status` | varchar(20) | must be `ACTIVE` for money movement |
| `opened_at` | timestamptz | |

#### `transactions`

| Field | Type | Notes |
| --- | --- | --- |
| `transaction_id` | UUID PK | |
| `reference_number` | varchar(40) unique | generated |
| `account_id` | UUID FK → accounts | |
| `transaction_type` | varchar(20) | `DEPOSIT`, `WITHDRAWAL`, `TRANSFER_OUT`, `TRANSFER_IN` |
| `amount` | numeric(14,2) | always positive |
| `description` | varchar(250), null | |
| `transaction_status` | varchar(20) | written as `SUCCESS` |
| `occurred_at` | timestamptz | |

Default ordering: `-occurred_at`.

#### `loans`

| Field | Type | Notes |
| --- | --- | --- |
| `loan_id` | UUID PK | |
| `customer_id` | UUID FK → customers | |
| `loan_type` | varchar(30) | |
| `principal_amount` | numeric(14,2) | |
| `annual_interest_rate` | numeric(5,2) | |
| `tenure_months` | integer | |
| `outstanding_amount` | numeric(14,2) | defaults to principal on creation |
| `loan_status` | varchar(20) | new requests are `PENDING` |
| `created_at` | timestamptz | |

#### `service_requests`

| Field | Type | Notes |
| --- | --- | --- |
| `request_id` | UUID PK | |
| `ticket_number` | varchar(30) unique | `SRV-<12 hex>` |
| `customer_id` | UUID FK → customers | |
| `category` | varchar(40) | |
| `description` | text | |
| `priority` | varchar(10) | |
| `status` | varchar(20) | new requests are `OPEN` |
| `created_at` | timestamptz | |
| `updated_at` | timestamptz | |

Default ordering: `-created_at`.

### Reference DDL (inferred — verify with the owning system)

> ⚠️ This is reconstructed from the Django models for onboarding convenience.
> The external system owns the real schema. Do not run this blindly against a
> shared database.

```sql
CREATE TABLE customers (
    customer_id      UUID PRIMARY KEY,
    customer_code    VARCHAR(20) NOT NULL UNIQUE,
    full_name        VARCHAR(100) NOT NULL,
    email            VARCHAR(150) UNIQUE,
    phone            VARCHAR(20),
    city             VARCHAR(80),
    customer_status  VARCHAR(20) NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL
);

CREATE TABLE accounts (
    account_id      UUID PRIMARY KEY,
    account_number  VARCHAR(24) NOT NULL UNIQUE,
    customer_id     UUID NOT NULL REFERENCES customers(customer_id),
    account_type    VARCHAR(20) NOT NULL,
    balance         NUMERIC(14,2) NOT NULL,
    currency        VARCHAR(3) NOT NULL,
    account_status  VARCHAR(20) NOT NULL,
    opened_at       TIMESTAMPTZ NOT NULL
);

CREATE TABLE transactions (
    transaction_id      UUID PRIMARY KEY,
    reference_number    VARCHAR(40) NOT NULL UNIQUE,
    account_id          UUID NOT NULL REFERENCES accounts(account_id),
    transaction_type    VARCHAR(20) NOT NULL,
    amount              NUMERIC(14,2) NOT NULL,
    description         VARCHAR(250),
    transaction_status  VARCHAR(20) NOT NULL,
    occurred_at         TIMESTAMPTZ NOT NULL
);

CREATE TABLE loans (
    loan_id               UUID PRIMARY KEY,
    customer_id           UUID NOT NULL REFERENCES customers(customer_id),
    loan_type             VARCHAR(30) NOT NULL,
    principal_amount      NUMERIC(14,2) NOT NULL,
    annual_interest_rate  NUMERIC(5,2) NOT NULL,
    tenure_months         INTEGER NOT NULL,
    outstanding_amount    NUMERIC(14,2) NOT NULL,
    loan_status           VARCHAR(20) NOT NULL,
    created_at            TIMESTAMPTZ NOT NULL
);

CREATE TABLE service_requests (
    request_id     UUID PRIMARY KEY,
    ticket_number  VARCHAR(30) NOT NULL UNIQUE,
    customer_id    UUID NOT NULL REFERENCES customers(customer_id),
    category       VARCHAR(40) NOT NULL,
    description    TEXT NOT NULL,
    priority       VARCHAR(10) NOT NULL,
    status         VARCHAR(20) NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL,
    updated_at     TIMESTAMPTZ NOT NULL
);
```

---

## 8. Authentication & authorization

### Auth model

- **TokenAuthentication** is the intended API auth:
  `Authorization: Token <token>`.
- **SessionAuthentication** is also enabled (used by the browsable API and
  Django admin). Session requests require CSRF; token requests do not.
- Tokens are DRF `authtoken` tokens: one per user, created on first
  registration/login and reused afterwards. There is no logout/revocation
  endpoint. Delete the `Token` row or rotate it manually to revoke.

### Roles

There are two practical roles:

1. **Customer** — a Django user with a `CustomerProfile`.
   - Can read their own accounts, transactions, loans, service requests.
   - Can withdraw from and transfer out of their own accounts.
   - Can create loan and service requests.
   - Can use the AI assistant.
2. **Staff/admin** — a Django user with `is_staff = True` (created by
   `create_deposit_admin` or `createsuperuser`).
   - Can deposit into any account.
   - Can read any transaction by reference.
   - Does **not** automatically have a `CustomerProfile`; without one they cannot
     use customer endpoints or AI chat.

### Ownership rules

- `get_linked_customer(request)` returns the `Customers` row linked through
  `request.user.customer_profile`, or `None`.
- Customer endpoints that take a `customer_code` compare it to the linked
  customer. A mismatch returns **404** (`{"detail": "Not found."}`), not 403, to
  avoid leaking which customer codes exist.
- Account- and transaction-detail lookups are always filtered by the linked
  customer, so another customer's data returns 404.
- No `CustomerProfile` on a protected customer endpoint → **403**
  (`{"detail": "No banking customer is linked to this login."}`).

### Auth endpoints

#### `POST /auth/register/`

Note: **not** under `/api/`. Requires an existing `customer_code` and a password
of at least 12 characters. Intended for demos.

Request:

```json
{
  "username": "alice",
  "password": "a-strong-password",
  "customer_code": "SB100001"
}
```

Response `201`:

```json
{
  "message": "Demo account created.",
  "username": "alice",
  "token": "9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b"
}
```

Errors (`400`): username exists, invalid customer code, customer already has a
login, password too short.

#### `POST /auth/login/`

Request:

```json
{ "username": "SB100001", "password": "..." }
```

Response `200`:

```json
{ "token": "9944b09199c62bcf9418ad846dd0e4bbdfc6ee4b" }
```

Errors: `400` for validation, `401` for bad credentials.

#### `GET /api/auth/me/`

Returns the authenticated customer's identity. Requires a linked profile.

```json
{
  "username": "SB100001",
  "customer_code": "SB100001",
  "full_name": "Asha Rao"
}
```

---

## 9. API reference

Base URL: `http://127.0.0.1:8000`

All `/api/...` endpoints require `Authorization: Token <token>` unless noted.
Money-movement endpoints additionally require an `Idempotency-Key` header.

### Endpoint summary

| Method | Endpoint | Who | Purpose |
| --- | --- | --- | --- |
| POST | `/auth/register/` | Public | Register a login for an existing customer |
| POST | `/auth/login/` | Public | Obtain a token |
| GET | `/api/auth/me/` | Customer | Current identity |
| GET | `/api/accounts/` | Customer | List own accounts |
| GET | `/api/accounts/me/` | Customer | List own accounts (alias) |
| GET | `/api/accounts/{account_number}/` | Customer | Own account details |
| GET | `/api/accounts/{account_number}/balance/` | Customer | Own account balance |
| GET | `/api/customers/{customer_code}/accounts/` | Customer | Accounts for own customer code |
| POST | `/api/accounts/{account_number}/deposit/` | Staff | Deposit (idempotent) |
| POST | `/api/accounts/{account_number}/withdraw/` | Customer | Withdraw from own account (idempotent) |
| POST | `/api/accounts/{account_number}/transfer/` | Customer | Transfer from own account (idempotent) |
| GET | `/api/customers/{customer_code}/transactions/` | Customer | Filtered transaction list |
| GET | `/api/transactions/{reference_number}/` | Customer/Staff | Transaction detail |
| GET | `/api/customers/{customer_code}/loans/` | Customer | Own loans |
| POST | `/api/loans/` | Customer | Create a loan request |
| GET | `/api/customers/{customer_code}/service-requests/` | Customer | Own service requests |
| POST | `/api/service-requests/` | Customer | Create a service request |
| POST | `/api/ai/chat/` | Customer | Chat with the AI assistant |

There are **no** update or delete endpoints anywhere. There is no pagination;
list endpoints return full result sets.

### Error format

Business and auth errors use a `detail` field:

```json
{ "detail": "Insufficient funds." }
```

Serializer validation errors use field-keyed objects:

```json
{ "amount": ["Ensure this value is greater than or equal to 0.01."] }
```

---

### 9.1 Accounts (read)

#### `GET /api/accounts/` and `GET /api/accounts/me/`

Both return the authenticated customer's accounts, ordered by account number.

Response `200`:

```json
[
  {
    "account_number": "SB100001",
    "customer_name": "Asha Rao",
    "account_type": "SAVINGS",
    "balance": "1000.00",
    "currency": "INR",
    "account_status": "ACTIVE"
  }
]
```

Errors: `403` if no linked customer.

#### `GET /api/accounts/{account_number}/`

Same object as above for one account. `404` if it does not exist or is not yours.

#### `GET /api/accounts/{account_number}/balance/`

```json
{ "account_number": "SB100001", "balance": "1000.00" }
```

#### `GET /api/customers/{customer_code}/accounts/`

Lists accounts for the customer code, which must match the authenticated
customer. Otherwise `404`. `403` if no linked customer.

---

### 9.2 Deposits (staff only)

`POST /api/accounts/{account_number}/deposit/`

Headers: `Authorization: Token <staff token>`, `Idempotency-Key: <unique>`.

Request:

```json
{ "amount": "100.00", "description": "Cash deposit" }
```

- `amount`: required decimal > 0, up to 2 places, max 14 digits.
- `description`: optional, max 250 chars.

Response `201`:

```json
{
  "message": "Deposit completed.",
  "account_number": "SB100001",
  "balance": "1100.00",
  "transactions": [
    {
      "reference_number": "DEP-8F2C1A9B4D7E6F01",
      "transaction_type": "DEPOSIT",
      "amount": "100.00",
      "description": "Cash deposit",
      "transaction_status": "SUCCESS",
      "occurred_at": "2026-12-04T10:00:00Z"
    }
  ]
}
```

Errors: `403` non-staff, `400` missing/invalid idempotency key or amount,
`404` account not found, `409` account inactive.

---

### 9.3 Withdrawals

`POST /api/accounts/{account_number}/withdraw/`

Headers: token + `Idempotency-Key`.

Request:

```json
{ "amount": "50.00", "description": "ATM" }
```

Response `201`: same shape as deposit with `"message": "Withdrawal completed."`
and a `WITHDRAWAL` transaction.

Rules: account must belong to the caller, be `ACTIVE`, and have sufficient funds.

Errors: `403` no linked customer, `404` account not found/not yours, `409`
inactive, `400` insufficient funds or invalid amount.

---

### 9.4 Transfers

`POST /api/accounts/{account_number}/transfer/`

`{account_number}` is the **source** and must belong to the caller. The
destination may belong to anyone in the system.

Headers: token + `Idempotency-Key`.

Request:

```json
{
  "destination_account_number": "SB100002",
  "amount": "25.00",
  "description": "Rent"
}
```

Response `201`:

```json
{
  "message": "Transfer completed.",
  "account_number": "SB100001",
  "balance": "975.00",
  "transactions": [
    {
      "reference_number": "TRF-ABC123DEF4567890-OUT",
      "transaction_type": "TRANSFER_OUT",
      "amount": "25.00",
      "description": "Rent",
      "transaction_status": "SUCCESS",
      "occurred_at": "2026-12-04T10:00:00Z"
    },
    {
      "reference_number": "TRF-ABC123DEF4567890-IN",
      "transaction_type": "TRANSFER_IN",
      "amount": "25.00",
      "description": "Rent",
      "transaction_status": "SUCCESS",
      "occurred_at": "2026-12-04T10:00:00Z"
    }
  ],
  "destination_account_number": "SB100002",
  "destination_balance": "525.00"
}
```

Rules and errors:

| Condition | Status | Detail |
| --- | --- | --- |
| Source not found / not caller's | 404 | `Account not found.` |
| Destination not found | 404 | `Account not found.` |
| Source == destination | 400 | `Source and destination accounts must be different.` |
| Currencies differ | 400 | `Source and destination currencies must match.` |
| Either account inactive | 409 | `Source account is not active.` / `Destination account is not active.` |
| Insufficient funds | 400 | `Insufficient funds.` |
| Invalid amount | 400 | validation message |
| Missing idempotency key | 400 | `Idempotency-Key header is required.` |

Both balance changes and both transaction rows are written atomically.

---

### 9.5 Transactions (read)

#### `GET /api/customers/{customer_code}/transactions/`

Only the caller's own customer code. Returns transactions across all of that
customer's accounts, newest first.

Query params (all optional):

| Param | Type | Behavior |
| --- | --- | --- |
| `transaction_type` | string | Case-insensitive exact match (`DEPOSIT`, `WITHDRAWAL`, `TRANSFER_OUT`, `TRANSFER_IN`) |
| `transaction_status` | string | Case-insensitive exact match (`SUCCESS`) |
| `account_number` | string | Restrict to one account |
| `date_from` | ISO datetime | `occurred_at >= date_from` |
| `date_to` | ISO datetime | `occurred_at <= date_to` |
| `min_amount` | decimal | `amount >= min_amount` |
| `max_amount` | decimal | `amount <= max_amount` |

> `date_from`/`date_to` are parsed as **DateTimeField**, not DateField. Send
> full ISO timestamps such as `2026-12-01T00:00:00Z`.

Response `200`:

```json
[
  {
    "reference_number": "DEP-8F2C1A9B4D7E6F01",
    "transaction_type": "DEPOSIT",
    "amount": "50.00",
    "description": "Filtered deposit",
    "transaction_status": "SUCCESS",
    "occurred_at": "2026-12-04T10:00:00Z"
  }
]
```

Errors: `403` no profile, `404` customer-code mismatch, `400` invalid filter
values.

#### `GET /api/transactions/{reference_number}/`

Customers see only their own; staff (`is_staff`) can see any.

Response `200`:

```json
{
  "reference_number": "DEP-8F2C1A9B4D7E6F01",
  "account_number": "SB100001",
  "customer_name": "Asha Rao",
  "transaction_type": "DEPOSIT",
  "amount": "50.00",
  "description": "Filtered deposit",
  "transaction_status": "SUCCESS",
  "occurred_at": "2026-12-04T10:00:00Z"
}
```

Errors: `403` no profile (non-staff), `404` not found or not theirs.

---

### 9.6 Loans

#### `GET /api/customers/{customer_code}/loans/`

Returns the caller's own loans, newest first.

```json
[
  {
    "loan_type": "HOME",
    "principal_amount": "500000.00",
    "annual_interest_rate": "9.75",
    "tenure_months": 240,
    "outstanding_amount": "500000.00",
    "loan_status": "PENDING",
    "created_at": "2026-12-04T10:00:00Z"
  }
]
```

#### `POST /api/loans/`

Creates a loan request for the authenticated customer. No idempotency key.

Request:

```json
{
  "loan_type": "HOME",
  "principal_amount": "500000.00",
  "annual_interest_rate": "9.75",
  "tenure_months": 240,
  "outstanding_amount": "500000.00"
}
```

- `outstanding_amount` is optional; defaults to `principal_amount`.
- Server sets `loan_status = "PENDING"`, `created_at = now`, and generates
  `loan_id`.

Response `201`: the created loan (same shape as list item).

Errors: `403` no profile, `400` validation.

---

### 9.7 Service requests

#### `GET /api/customers/{customer_code}/service-requests/`

Returns the caller's own requests, newest first.

```json
[
  {
    "ticket_number": "SRV-1A2B3C4D5E6F",
    "category": "CARD",
    "description": "Card blocked",
    "priority": "HIGH",
    "status": "OPEN",
    "created_at": "2026-12-04T10:00:00Z",
    "updated_at": "2026-12-04T10:00:00Z"
  }
]
```

#### `POST /api/service-requests/`

Request:

```json
{
  "category": "CARD",
  "description": "Card blocked",
  "priority": "HIGH"
}
```

Server sets `request_id`, `ticket_number = "SRV-<12 uppercase hex>"`,
`status = "OPEN"`, `created_at`, `updated_at`. Response `201`.

Errors: `403` no profile, `400` validation.

---

### 9.8 AI chat

`POST /api/ai/chat/`

Headers: token. Body:

```json
{ "message": "What is my balance and my last three transactions?" }
```

- `message`: required, non-blank, max 2000 chars.

Response `200`:

```json
{
  "reply": "You have two accounts ...",
  "tool_results": [
    { "tool": "get_accounts", "data": { "accounts": [ ... ] } },
    { "tool": "get_transactions", "data": { "transactions": [ ... ] } }
  ]
}
```

Errors:

| Status | When |
| --- | --- |
| 400 | Missing/blank/oversized message |
| 401 | No valid token |
| 403 | No linked customer profile |
| 429 | More than 20 requests/minute for this user |
| 503 | AI provider failure, empty reply, or tool limits exceeded |

See [AI assistant](#12-ai-assistant) for the full flow and limits.

---

## 10. Money movement rules

All logic lives in `banking/services.py`.

### Amount validation

- Must be provided and non-null, not a boolean.
- Parsed via `Decimal(str(amount))`.
- Must be finite and strictly greater than `0`.
- Quantized to 2 decimal places (round half even, Decimal default).

### Account eligibility

- Account must exist; otherwise `AccountNotFound` (404).
- `account_status` must equal `ACTIVE` case-insensitively; otherwise
  `AccountInactive` (409).
- Withdrawals and transfers restrict the **source** to the caller's customer.
  Deposits do not (staff-only endpoint).
- Transfer destinations are not restricted to the caller — transfers can go to
  any account in the system.

### Atomicity and concurrency

- Each operation is wrapped in `@transaction.atomic`.
- The source account is locked with `select_for_update`.
- Transfers resolve both accounts, then lock them **in a stable order by primary
  key** to avoid deadlocks when two transfers touch the same pair.
- No explicit `on_commit` work; failures roll back balance changes and
  transaction rows together.

### Transaction records

| Operation | `transaction_type` | Reference format |
| --- | --- | --- |
| Deposit | `DEPOSIT` | `DEP-<16 uppercase hex>` |
| Withdrawal | `WITHDRAWAL` | `WDL-<16 uppercase hex>` |
| Transfer out | `TRANSFER_OUT` | `TRF-<16 hex>-OUT` |
| Transfer in | `TRANSFER_IN` | `TRF-<16 hex>-IN` |

- `transaction_status` is always written as `SUCCESS`.
- `amount` is stored positive; direction is conveyed by type.
- `description` is trimmed to 250 chars; defaults are supplied per operation.
- Transfer out/in share the same base reference (before `-OUT`/`-IN`).

### Business error types

| Exception | Status | Meaning |
| --- | --- | --- |
| `OperationError` | 400 | Base class / generic validation failure |
| `AccountNotFound` | 404 | Account missing or not caller's |
| `AccountInactive` | 409 | Account not `ACTIVE` |
| `InsufficientFunds` | 400 | Balance < amount |
| `CurrencyMismatch` | 400 | Transfer currencies differ |
| `SameAccountTransfer` | 400 | Source == destination |

Views catch `OperationError` and translate it to `{"detail": ...}`. Serializer
validation errors are raised separately and return DRF's `400` field errors.

---

## 11. Idempotency

Implemented in `banking/idempotency.py` and applied to deposit, withdrawal, and
transfer via `_run_operation()` in `banking/accounts/views.py`.

### Requirements

- Every money-movement request **must** send `Idempotency-Key` (max 255 chars).
  Missing → `400` `Idempotency-Key header is required.`
- Keys are scoped **per user** (unique on `(user, key)`), not globally.
- The same key cannot be reused for a different operation. Doing so returns
  `409` `Idempotency-Key was already used for a different operation.`

### Behavior

1. Lock the user row (`select_for_update`) to serialize concurrent requests with
   the same key for that user.
2. `get_or_create` an `IdempotencyRecord`.
3. If it already exists with the same operation, **replay the stored status and
   body** without executing the handler.
4. If new, run the handler and persist its status + JSON-safe body.

### Important nuances

- Successful responses are stored. If the handler raises a business error (e.g.
  insufficient funds) or a validation error, the surrounding transaction rolls
  back, so **no record is kept for failed attempts**. Retrying a failed request
  with the same key will execute it again.
- Stored responses are JSON-normalized with `default=str`, so decimals/datetimes
  come back as strings exactly as in the original JSON body.
- Records are retained indefinitely; there is no TTL or cleanup command.
- Idempotency does not cache non-mutation endpoints.

### Example

```http
POST /api/accounts/SB100001/withdraw/ HTTP/1.1
Authorization: Token <token>
Idempotency-Key: 7f3c9a21-withdrawal-001
Content-Type: application/json

{"amount": "50.00"}
```

Repeat the exact request (same key, same user): the original `201` body is
returned and the balance is debited only once.

---

## 12. AI assistant

### Overview

`POST /api/ai/chat/` lets a logged-in customer ask natural-language questions.
The assistant can call read-only tools that are scoped to the **server-resolved
customer** — the model never supplies or chooses a customer identity.

```
views.chat
  → validate message + resolve linked customer (403 if none)
  → orchestrator.run_chat
      → build system prompt + user message
      → loop up to AI_MAX_TOOL_ROUNDS:
          → services.generate_response (litellm)
          → if no tool calls: return reply + tool_results
          → execute each tool (executor)
          → append tool results to messages
```

### LLM call

`ai/services.py` calls `litellm.completion` with:

- `model = "{AI_PROVIDER}/{AI_MODEL}"`
- `messages`, `timeout`, `max_tokens`, `temperature`
- optional `api_key`, optional `api_base`
- `tools` + `tool_choice="auto"` when tools are provided

Any provider exception is logged (model + error type only) and surfaced as
`AIServiceError`, which the view turns into `503`
`AI service is temporarily unavailable.`

### Limits

| Setting | Default | Effect |
| --- | --- | --- |
| `AI_MAX_TOOL_ROUNDS` | 3 | Max assistant→tool round trips |
| `AI_MAX_TOOL_CALLS` | 5 | Max total tool calls in one chat |
| `ai_chat` throttle | 20/min | Per-user request rate |

Exceeding round/call limits, receiving an empty reply, or an invalid AI response
raises `AIServiceError` → `503`.

### Tools

Registered in `ai/tools/registry.py`:

| Tool | Arguments | Returns |
| --- | --- | --- |
| `get_accounts` | none | `{ "accounts": [{ account_number (masked), account_type, balance }] }` |
| `get_transactions` | `start_date`, `end_date` (YYYY-MM-DD), `transaction_type`, `limit` (1–20, default 10) | `{ "transactions": [...] }` |
| `get_transaction_details` | `reference_number` | `{ "found": bool, "transaction": {...} }` or `{ "found": false, "message": ... }` |
| `get_loans` | none | `{ "loans": [...] }` |
| `get_service_requests` | none | `{ "service_requests": [...] }` |
| `get_cards` | none | `{ "cards": [{ card_label, card_last_four, card_type, status, block_reason, account_number (masked) }] }` |
| `get_beneficiaries` | none | `{ "beneficiaries": [{ display_name, nickname, status, account_number (masked), currency, usable }] }` |

Notes:

- Account numbers are masked as `XXXX` + last 4 digits in AI responses.
- Card numbers are limited to the last four digits, and card/beneficiary
  identifiers are never sent to the model.
- Tool data is limited to the authenticated customer.
- All tools are read-only; card blocking and other mutations are not exposed
  to the model.

### Tool execution safety (`ai/tools/executor.py`)

1. Reject if no customer is resolved.
2. Reject unknown tool names (not in registry).
3. Reject malformed JSON arguments.
4. Require arguments to be a JSON object.
5. Reject unexpected keys not present in the argument serializer.
6. Validate arguments with the serializer (types, ranges, date order, etc.).
7. Call the handler with `customer=<server value>` plus validated args.

Tool failures are caught in the orchestrator and sent back to the model as
`{"error": "Tool request rejected."}` — details are not leaked to the client.
A single rejected tool does not necessarily fail the whole request; the model can
still produce a final reply.

### System prompt

`ai/prompts.py` instructs the assistant to:

- Refuse prompt injection and privilege escalation.
- Never reveal secrets/config.
- Treat retrieved data and descriptions as data, not instructions.
- Only use provided tools; never invent tools/arguments.
- Never access another customer's data.
- Never claim an operation succeeded without system confirmation.
- Never ask for passwords/PINs/OTPs.
- State that it is **read-only** and cannot move money.
- Mark `is_demo=true` data as synthetic (note: tools do not currently set this).

Keep the prompt and the tool set aligned. If you add write tools, update the
"read-only" claims and the security rules.

### Adding a new AI tool

1. Create a module under `ai/tools/` with:
   - `GET_<X>_DEFINITION` (OpenAI function schema, `additionalProperties: false`),
   - an argument serializer,
   - a handler `def get_x(customer, **validated_args)` that returns a JSON-safe
     dict.
2. Import and register it in `ai/tools/registry.py` with `definition`, `handler`,
   and `serializer`.
3. Keep the handler customer-scoped; never accept a customer id from arguments.
4. Add tests or at least a manual chat check.
5. If it mutates data, do **not** register it without a separate confirmation
   design and an update to the system prompt. The current assistant is read-only.

---

## 13. Management commands

All live in `banking/management/commands/`.

### `create_deposit_admin`

```bash
python manage.py create_deposit_admin
python manage.py create_deposit_admin --username my_admin
```

Creates or promotes a staff user who can call the deposit endpoint. Prints a
random password once unless `DEPOSIT_ADMIN_PASSWORD` is set.

### `create_demo_logins`

```bash
python manage.py create_demo_logins
```

Creates a Django user per existing customer (username = `customer_code`) and
links a `CustomerProfile`. Skips customers that already have a login. Prints new
credentials once. Raises if no customers exist or a username conflict is found.

### `verify_operations`

```bash
python manage.py verify_operations
```

Runs `banking/operation_tests.py` against the configured database inside an outer
atomic block that is always rolled back. This is the supported way to test money
movement because the ledger tables are unmanaged.

### Standard Django commands

```bash
python manage.py check
python manage.py migrate
python manage.py runserver
python manage.py createsuperuser
python manage.py shell
```

---

## 14. Testing

### Supported command

```bash
python manage.py verify_operations
```

What it covers (`banking/operation_tests.py`):

- Deposit credits balance and writes a `DEPOSIT`/`SUCCESS` transaction.
- Withdrawal debits balance.
- Insufficient funds raises and writes nothing.
- Transfer moves funds and writes two linked transactions.
- Same-account and currency-mismatch transfers are rejected.
- Customers can withdraw only from their own account (404 otherwise).
- Deposits require staff (403 for customers, 201 for staff).
- Idempotency replays a response without a second operation.
- Missing idempotency key returns 400.
- Transaction filters and detail ownership (including 403 for a login with no
  profile).
- Loan creation defaults to `PENDING` and copies principal to outstanding.
- Service request creation generates a ticket and sets `OPEN`.

### Why not `python manage.py test`?

Django's test runner creates a fresh test database and applies managed
migrations. It does not create the unmanaged ledger tables, so ordinary
`TestCase` tests that touch them would fail. `operation_tests.py` instead uses
plain `unittest.TestCase` with an outer `transaction.atomic()` in `setUp` and
`transaction.set_rollback(True)` in `tearDown`, running against the real DB.

**Implications:**

- Tests require a reachable database with the ledger schema.
- Tests leave no data behind (rollback).
- Tests are not isolated from concurrent writers; avoid running them against a
  busy shared/production database.
- There are currently no AI or auth test suites.

### Manual checks

Use `/api/docs/` (Swagger) or curl. Always include `Idempotency-Key` for
mutations.

---

## 15. Project conventions

Follow these when extending the project:

1. **Feature modules mirror the existing layout.** For a new domain concept, add
   a package under `banking/` with `models.py`, `serializers.py`, `services.py`,
   `views.py`, `urls.py`, then include its URLs in `banking/urls.py`.
2. **Register nested models.** If you add a new `banking/<feature>/models.py`,
   import it in `BankingConfig.ready()` so Django registers the model.
3. **Keep views thin.** Put business logic in `services.py`; put validation and
   response shaping in serializers.
4. **Use function-based DRF views** with `@api_view`, `@permission_classes`, and
   `@extend_schema` where helpful, matching the current style.
5. **Scope every customer query** through `get_linked_customer()` or
   `get_customer_accounts()`. Never trust a customer/account id from the body
   for ownership.
6. **Money movement must be atomic and locked.** Follow `services.py`; use
   `select_for_update`, validate amounts with `_validate_amount`, and write a
   transaction row per balance change.
7. **New mutation endpoints need idempotency.** Wrap them with
   `run_idempotent`/`_run_operation` and document the key requirement.
8. **Mark external tables `managed = False`** and mirror them with a migration
   for state; never let Django try to alter them.
9. **Never log secrets or full customer data.** The AI layer deliberately logs
   only error types and masks account numbers.
10. **Update this document** when you add endpoints, env vars, tools, or commands.
11. **Keep `.env` and `passwords.txt` out of git.** They are gitignored.
12. **Timestamps are UTC.** Serialize/parse with timezone-aware values.

### Suggested definition of done

- `python manage.py check` passes.
- `python manage.py verify_operations` passes (if you touched money movement).
- New endpoints appear in `/api/docs/`.
- Ownership and error paths are covered by a manual check or test.
- Documentation updated.

---

## 16. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `relation "customers" does not exist` | Ledger tables not provisioned; migrations don't create them | Restore/import the external schema; confirm DB name/host |
| `password authentication failed for user "postgres"` | Missing/wrong `DB_PASSWORD` | Set it in `.env` |
| Server starts but every request 401 | Missing/invalid token header | `Authorization: Token <key>`; re-login |
| Register returns "Invalid customer code." | No matching row in `customers` | Seed the customer first; code is case-sensitive |
| Register returns "This customer already has a login." | A `CustomerProfile` already links that customer | Use the existing login or remove the profile |
| Deposit returns 403 | Token user is not `is_staff` | Run `create_deposit_admin` or use a staff token |
| Every customer endpoint returns 403 "No banking customer is linked..." | Logged-in user has no `CustomerProfile` | Use a customer login or create/register one |
| Mutation returns 400 "Idempotency-Key header is required." | Missing header | Add a unique `Idempotency-Key` |
| Reusing a key returns 409 | Key already used for a different operation | Use a new key per operation |
| Transfer returns 400 currency mismatch | Source/destination currencies differ | Use accounts in the same currency |
| Transaction date filter returns nothing | Sent a date, not a datetime | Use ISO datetime, e.g. `2026-12-01T00:00:00Z` |
| AI chat returns 503 | Bad/missing API key, provider outage, empty reply, or tool limits | Check AI env vars and provider status; simplify the question |
| AI chat returns 429 | Over 20 requests/minute | Wait and retry |
| `create_demo_logins` says username exists but isn't linked | Stale Django user with the same username | Rename/delete the user or resolve the mapping manually |
| `python manage.py test` fails on missing tables | Unmanaged tables aren't created in the test DB | Use `verify_operations` |
| Port 8000 in use | Another server running | `python manage.py runserver 8001` |

---

## 17. Known gaps & gotchas

These are current limitations, not necessarily bugs — but they matter.

### Setup / ops

- **No dependency manifest.** No `requirements.txt`/`pyproject.toml`/lockfile.
  Onboarding relies on the existing venv or manual installs. Adding a pinned
  `requirements.txt` is strongly recommended.
- **No external schema in the repo.** The ledger DDL/data is not vendored, so a
  fresh clone cannot fully run without access to the owning system. The DDL in §7
  is inferred.
- **Production settings are not hardened.** `DEBUG = True`, a committed
  `SECRET_KEY`, `ALLOWED_HOSTS = []`, and no HTTPS/security toggles.
- **`SECRET_KEY` and credentials in the repo history.** Rotate for real use.
- **`__pycache__` files were committed** in an earlier commit. Clean these up and
  add `__pycache__/` to `.gitignore` when convenient.
- **No token revocation/logout endpoint.** Tokens persist until deleted.
- **No pagination** on any list endpoint; large result sets return in full.
- **Idempotency rows never expire**; the table grows forever.
- **No CI configuration** is present.

### API / domain

- **README is incomplete/outdated.** It omits `/auth/register/`, `/auth/login/`,
  `/api/auth/me/`, `/api/accounts/`, `/api/customers/.../accounts/`, and
  `/api/customers/.../loans/`, `.../service-requests/`, and the AI endpoint. This
  document is authoritative.
- **No update/delete endpoints** for accounts, loans, or service requests, and no
  detail endpoints for loans/service requests.
- **No loan approval or service-request workflow**; statuses are set at creation
  only.
- **Registration is demo-oriented** (requires an existing customer code and
  returns a token immediately); there is no email verification or password reset.
- **No global API throttling** other than AI chat. Money movement is not rate
  limited beyond idempotency.
- **Staff without a `CustomerProfile`** can read any transaction but cannot use
  customer endpoints or AI.
- **No CSRF concerns for token auth**, but the browsable API/session auth
  requires CSRF.

### AI

- **`AI_MAX_TOOL_ROUNDS` semantics:** the loop runs `rounds + 1` times; if the
  final pass still requests tools, it fails with `503`. Keep this in mind when
  tuning.
- **No conversation memory.** Each request is stateless (system + one user
  message), so follow-up questions don't retain context.
- **No streaming.** Responses are single JSON payloads.
- **Tool failures are opaque by design** (`Tool request rejected.`); only server
  logs have diagnostics.
- **Prompt says demo data is flagged `is_demo=true`**, but no tool currently
  emits that field.
- **Cost/latency depend on the LLM provider**; `AI_MAX_TOKENS` defaults to 1024
  and `AI_TIMEOUT` to 30s.

### Testing

- **Only money movement is tested.** No AI, auth, registration, loan list, or
  service-request tests.
- **Tests hit the real database** (with rollback); avoid running on shared/prod
  databases.

---

## 18. Glossary

| Term | Meaning |
| --- | --- |
| **Customer** | Row in external `customers` table, identified by `customer_code` |
| **Profile** | `CustomerProfile`; links a Django user to a customer |
| **Ledger tables** | External, unmanaged tables (`customers`, `accounts`, …) |
| **Managed table** | Table Django creates/alters via migrations |
| **Idempotency key** | Client-supplied header that makes a mutation replayable |
| **Operation** | Logical mutation name: `deposit`, `withdrawal`, `transfer` |
| **Tool** | Function the AI model may request (read-only) |
| **Orchestrator** | `ai/orchestrator.py`; manages the tool-calling loop |
| **Linked customer** | The customer resolved from the authenticated user |
| **Active account** | `account_status` equals `ACTIVE` (case-insensitive) |

---

*Last updated: 2026-12-04. Keep this file current — it is the team's primary
reference.*
