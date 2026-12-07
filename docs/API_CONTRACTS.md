# Verified API contracts

These contracts are based on URL routing, serializers, permissions, tests, and
sanitized local runtime checks. Authentication uses `Authorization: Token <key>`.
Sensitive orchestration routes additionally require
`X-BankSahayak-Service-Key` when `REQUIRE_INTERNAL_SERVICE_AUTH=true`; the
frontend must not receive or send this secret.

## Authentication

| Method | Path | Auth | Result |
| --- | --- | --- | --- |
| POST | `/auth/register/` | Public, disabled by default | Enabled only when explicitly configured; otherwise 403 |
| POST | `/auth/login/` | Public | `{username,password}` → 200 `{token}`; invalid credentials → 401 |
| GET | `/api/auth/me/` | Customer token | Linked identity; no profile → 403 |

## Account and transaction reads

| Method | Path | Auth | Result |
| --- | --- | --- | --- |
| GET | `/api/accounts/` | Customer token | Own account list, 200 |
| GET | `/api/accounts/me/` | Customer token | Own account list, 200 |
| GET | `/api/accounts/{account_number}/` | Customer token | Own detail; another customer → 404 |
| GET | `/api/accounts/{account_number}/balance/` | Customer token | `{account_number,balance}` |
| GET | `/api/customers/{customer_code}/accounts/` | Customer token | Own customer code only |
| GET | `/api/customers/{customer_code}/transactions/` | Customer token | Own paginated transactions with validated filters |
| GET | `/api/transactions/{reference_number}/` | Customer token | Own transaction detail |

Account objects contain `account_number`, `customer_name`, `account_type`,
`balance`, `currency`, and `account_status`. All monetary values are canonical
decimal strings, including balances, amounts, principal, outstanding amount,
and interest rate. Transaction items contain
`reference_number`, `transaction_type`, `amount`, `description`,
`transaction_status`, and `occurred_at`.

## Financial mutations

| Method | Path | Auth | Required header | Result |
| --- | --- | --- | --- | --- |
| POST | `/api/accounts/{account_number}/deposit/` | Staff | `Idempotency-Key` | Deposit result, 201; customer → 403 |
| POST | `/api/accounts/{account_number}/withdraw/` | Customer owner | `Idempotency-Key` | Withdrawal result, 201 |
| POST | `/api/accounts/{account_number}/transfer/` | Customer source owner | `Idempotency-Key` | Transfer result, 201 |

Amounts are decimal strings in operation and transaction serializers. Transfer
requests additionally use `destination_account_number`.

### Idempotency contract

Every financial mutation requires a non-empty `Idempotency-Key` header of at
most 255 characters. The backend creates a SHA-256 request fingerprint from
validated effective parameters: operation name, account identifiers, canonical
two-decimal amount, and effective description. Raw request JSON, credentials,
and tokens are never fingerprinted.

`10`, `10.0`, and `10.00` represent the same amount. Blank or null
descriptions normalize to the operation's existing default; a different
effective description is a different request.

- New key: execute once and store the original status and response.
- Same user, operation, and fingerprint: replay the stored response unchanged.
- Same user with a different operation or fingerprint: HTTP 409 with
  `{"detail":"...","code":"IDEMPOTENCY_CONFLICT"}` and no ledger change.
- Missing key: HTTP 400; invalid requests do not reserve a key.
- Legacy record without a fingerprint: HTTP 409 with
  `IDEMPOTENCY_LEGACY_RECORD_UNVERIFIABLE`; it is never guessed, deleted, or
  executed.

The reservation, account row locks, ledger writes, and stored response share
one PostgreSQL transaction. Concurrent requests for the same user are
serialized by a database row lock; a retry waits for completion, then replays
the committed result or can safely retry after a rollback. Authentication and
ownership checks still run before replay.

#### Agent integration

The future deterministic orchestration layer should generate one unique key
per confirmed logical action, persist it with the pending action, and reuse it
only for retries of that exact action. It must never reuse a key after changing
financial parameters, create a new key automatically after an uncertain
execution outcome, or report success without a verified backend response.
Possession of a key is not user confirmation; secondary voice confirmation
remains outside this banking backend.

Withdrawals and transfers require the internal service key in the final
integration profile. The same header is required for card blocking, loan
creation, service-request creation, and sensitive beneficiary resolution. A
missing or invalid key returns 403 with `INTERNAL_SERVICE_AUTH_REQUIRED` before
mutation or exact destination resolution; customer authentication and ownership
checks remain independent.

Historical transaction, loan, and service-request lists return:

```json
{"count": 0, "next": null, "previous": null, "results": []}
```

The default page size is 20 and the maximum `page_size` is 100. Ordering is
deterministic with timestamp descending plus the model UUID as a secondary
key. Pagination is applied after customer ownership and query-filter checks.
Transaction date boundaries are inclusive and timezone-aware. Unknown filters,
malformed dates/amounts, reversed date ranges, reversed amount ranges, and
unsupported established transaction types/statuses return `VALIDATION_ERROR`.

## Loans, service requests, and AI

| Method | Path | Auth | Result |
| --- | --- | --- | --- |
| GET | `/api/customers/{customer_code}/loans/` | Customer token | Own loans |
| GET | `/api/loans/{loan_id}/` | Customer token | Own loan detail; other customer → 404 |
| POST | `/api/loans/` | Customer token + `Idempotency-Key` | Creates `PENDING` loan, 201 |
| GET | `/api/customers/{customer_code}/service-requests/` | Customer token | Own requests |
| GET | `/api/service-requests/{ticket_number}/` | Customer token | Own ticket detail; other customer → 404 |
| POST | `/api/service-requests/` | Customer token + `Idempotency-Key` | Creates `OPEN` request with ticket, 201 |
| GET | `/health/` | Public | Liveness, no database access |
| GET | `/ready/` | Public | PostgreSQL and required ledger-table readiness; unavailable → 503 |
| POST | `/api/ai/chat/` | Customer token | Disabled by default; provider failure → 503 |

## Cards and beneficiaries

| Method | Path | Auth | Result |
| --- | --- | --- | --- |
| GET | `/api/cards/me/` | Customer token | Paginated owned, masked cards |
| GET | `/api/cards/{card_id}/` | Customer token | Owned masked card; other customer → 404 |
| POST | `/api/cards/{card_id}/block/` | Customer token | `Idempotency-Key`; block card, 200 |
| POST | `/api/cards/{card_id}/unblock/` | Customer token | `Idempotency-Key`; restore card, 200 |
| GET | `/api/beneficiaries/me/` | Customer token | Paginated owned beneficiaries; optional validated `search` |
| GET | `/api/beneficiaries/{beneficiary_id}/` | Customer token | Owned beneficiary with masked destination |
| GET | `/api/beneficiaries/{beneficiary_id}/resolve/` | Customer token | Sensitive exact destination resolution; no-store |

Card blocking accepts only `LOST`, `STOLEN`, `DAMAGED`, `SUSPECTED_FRAUD`, or
`OTHER`. Blocking and unblocking use the existing idempotency contract and
return `CARD_ALREADY_BLOCKED` or `CARD_ALREADY_ACTIVE` for a new key against a
card already in the requested state.
Beneficiary resolution returns an exact destination account number only when
the owned beneficiary and linked account are usable. Inactive resolution omits
the full account number and returns `BENEFICIARY_INACTIVE` or
`DESTINATION_ACCOUNT_INACTIVE`.

## Error contract

DRF-generated errors use:

```json
{"code":"VALIDATION_ERROR", "detail":"Request validation failed.", "errors":{}}
```

Implemented codes include `AUTHENTICATION_REQUIRED`, `INVALID_TOKEN`,
`PERMISSION_DENIED`, `RESOURCE_NOT_FOUND`, `VALIDATION_ERROR`,
`INVALID_CREDENTIALS`, `INSUFFICIENT_FUNDS`, `ACCOUNT_INACTIVE`,
`CURRENCY_MISMATCH`, `IDEMPOTENCY_CONFLICT`,
`IDEMPOTENCY_LEGACY_RECORD_UNVERIFIABLE`, `RATE_LIMIT_EXCEEDED`, and
`SERVICE_UNAVAILABLE`. Existing status semantics and throttling headers remain
unchanged.

## Runtime findings

- Missing authentication returns HTTP 403 because session authentication is
  listed before token authentication.
- Invalid token returned HTTP 403 in the baseline test.
- Account detail and balance enquiry both serialize balance as `"5220.00"`.

## OpenAPI

Generated artifact: `docs/openapi.yaml`.

```bash
python manage.py spectacular --file docs/openapi.yaml --validate
```

Generation and validation complete without serializer-inference errors or
operationId collisions. The generated artifact is `docs/openapi.yaml`.

## Security-gated endpoints

With default configuration, `POST /auth/register/` returns HTTP 403 with
`Public registration is disabled for this environment.` and has no side effects.
`POST /api/ai/chat/` returns HTTP 503 with
`The legacy AI endpoint is disabled for this environment.` and does not invoke
LiteLLM.
