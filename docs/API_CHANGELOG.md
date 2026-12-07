# API changelog

## Unreleased

Additive changes:

- `POST /api/cards/{card_id}/unblock/` restores a blocked owned card to
  `ACTIVE`, clearing its blocking metadata. It mirrors card blocking:
  customer token plus `X-BankSahayak-Service-Key`, `Idempotency-Key`, and the
  existing conflict contracts (`IDEMPOTENCY_CONFLICT`, `CARD_ALREADY_ACTIVE`).
- The AI tool registry exposes `unblock_card`. Like `block_card`, it creates a
  pending human approval (`card_unblock`) instead of changing the card
  directly.

## BS-BE-007

### Breaking or shape-changing changes

| Endpoint | Previous | Current | Consumer action |
| --- | --- | --- | --- |
| `GET /api/accounts/{account_number}/balance/` | JSON number such as `5220.0` | Decimal string such as `"5220.00"` | Parse as a decimal string; do not use binary floating point. |
| `GET /api/customers/{customer_code}/transactions/` | Bare array | `{count,next,previous,results}` | Read `results` and follow only same-origin pagination links. |
| `GET /api/customers/{customer_code}/loans/` | Bare array | `{count,next,previous,results}` | Read `results`. |
| `GET /api/customers/{customer_code}/service-requests/` | Bare array | `{count,next,previous,results}` | Read `results`. |

### Additive changes

- `/health/` and `/ready/` are public operational endpoints.
- Standard DRF errors now include `code`, `detail`, and `errors` where the
  centralized exception handler applies.
- OpenAPI contains explicit request/response schemas and unique operation IDs.
- `page` and bounded `page_size` are available on historical lists.

Endpoint paths, authentication architecture, idempotency requirements, status
semantics for financial operations, ownership filtering, and account-list
response shape are preserved.

## BS-BE-009

`POST /api/loans/` and `POST /api/service-requests/` now require
`Idempotency-Key`, reject unsupported fields, and replay exact successful
requests. Changed parameters return the existing 409 conflict contract.

Additive routes:

- `GET /api/loans/{loan_id}/`
- `GET /api/service-requests/{ticket_number}/`

Loan creation remains a prototype request flow: the caller supplies the
interest rate, status is always `PENDING`, and no eligibility or approval
decision is performed. Service requests remain `OPEN` with no support workflow.

## BS-BE-010

Sensitive orchestration routes now require both the existing customer token and
`X-BankSahayak-Service-Key` when `REQUIRE_INTERNAL_SERVICE_AUTH=true`:

- customer withdrawal and transfer;
- card blocking;
- loan creation;
- service-request creation; and
- beneficiary resolution.

Missing or invalid service authentication returns 403 with
`INTERNAL_SERVICE_AUTH_REQUIRED`. Existing ownership, staff authorization,
idempotency, throttling, response shapes, and paths are preserved. Health and
readiness remain public. The agent-facing capability manifest is published at
`docs/integration/banking_tools.json`.

## BS-BE-008

Additive endpoints:

- `GET /api/cards/me/`
- `GET /api/cards/{card_id}/`
- `POST /api/cards/{card_id}/block/`
- `GET /api/beneficiaries/me/`
- `GET /api/beneficiaries/{beneficiary_id}/`
- `GET /api/beneficiaries/{beneficiary_id}/resolve/`

Card and beneficiary models are new Django-managed tables. Existing unmanaged
ledger tables, balances, transactions, authentication, and transfer contracts
are unchanged. Card blocking is a new idempotent write-risk endpoint;
beneficiary resolution is a sensitive customer-token read and is not
FastAPI-exclusive in this prototype.
