# Frontend API handover

## Authentication

Use `POST /auth/login/` with `{username,password}`. Store the returned token in
the frontend's protected session mechanism and send `Authorization: Token <token>`
for authenticated requests. `POST /auth/register/` is disabled by default.
`GET /api/auth/me/` returns only `username`, `customer_code`, and `full_name`.
It never returns passwords or token values.

## Response rules

Treat every monetary value as a decimal string. Do not convert balances or
amounts to JavaScript `number` values for financial decisions. Historical lists
use `{count,next,previous,results}` with default 20 and maximum 100 items per
page. Account lists remain bare arrays for compatibility.

Errors should render the stable `code` and `detail` fields and may inspect
`errors` for field-level validation. Cross-customer resources continue to
return not-found semantics to preserve privacy.

## Financial actions

Withdrawals and transfers require an `Idempotency-Key`; deposits are staff-only
and are not exposed to the future customer-facing agent. The UI must not treat a
key as confirmation. A changed request with an existing key returns 409.

Protected integration mutations also require the internal
`X-BankSahayak-Service-Key` header when `REQUIRE_INTERNAL_SERVICE_AUTH=true`.
The frontend must not hold or send this secret; browser traffic should go
through the FastAPI orchestration layer.

Loan and service-request creation also require an `Idempotency-Key`. Reuse the
same key only for an identical retry: `POST /api/loans/` creates a `PENDING`
request and `POST /api/service-requests/` creates an `OPEN` request with a
generated ticket. Changed parameters return 409. Details are available from
`GET /api/loans/{loan_id}/` and `GET /api/service-requests/{ticket_number}/`;
both are ownership-protected.

## Operational endpoints

Use `/health/` for process liveness and `/ready/` for local dependency readiness.
The readiness response is 503 when PostgreSQL or required ledger tables are
unavailable. No customer data is returned.

Cards are displayed only with `card_last_four` and masked account references.
Card blocking is a write-risk flow requiring controlled orchestration and
separate confirmation. Beneficiary lists and details show masked destination
accounts; the resolution endpoint is a sensitive customer-token API for the
server-side adapter and must not be proxied into ordinary browser responses.
The future FastAPI service retains Django tokens server-side and never places
full destination account numbers in model prompts.
