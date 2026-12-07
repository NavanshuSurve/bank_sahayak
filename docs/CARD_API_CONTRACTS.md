# Card API contracts

All endpoints require Django token authentication and derive ownership from the
authenticated customer's linked accounts. Card lists use the standard bounded
pagination envelope `{count,next,previous,results}`.

## `GET /api/cards/me/`

Returns the authenticated customer's cards, ordered by label and UUID. Empty
customers receive an empty `results` list. Card objects contain `card_id`,
`card_last_four`, `card_label`, `card_type`, `status`, `issued_at`,
`blocked_at`, `block_reason`, and `account_number_masked`. The mask is `****`
plus the last four account-number characters, or `****` when the identifier is
shorter than four characters. No full card or account number is returned.

## `GET /api/cards/{card_id}/`

Returns the same masked card object for an owned card. A malformed, missing, or
cross-customer identifier returns `404 RESOURCE_NOT_FOUND`.

## `POST /api/cards/{card_id}/block/`

Request body:

```json
{"reason":"LOST"}
```

Required header: `Idempotency-Key`. Supported reasons are `LOST`, `STOLEN`,
`DAMAGED`, `SUSPECTED_FRAUD`, and `OTHER`. A successful first request returns
HTTP 200 and the blocked card. Exact retries replay the response. Conflicting
key reuse returns the existing HTTP 409 `IDEMPOTENCY_CONFLICT` contract. A new
key against an already blocked card returns HTTP 409 `CARD_ALREADY_BLOCKED`.

## `POST /api/cards/{card_id}/unblock/`

No request body. Required header: `Idempotency-Key`. A successful first request
returns HTTP 200 and the active card with `blocked_at` and `block_reason`
cleared. Exact retries replay the response. Conflicting key reuse returns the
existing HTTP 409 `IDEMPOTENCY_CONFLICT` contract. A new key against an already
active card returns HTTP 409 `CARD_ALREADY_ACTIVE`.

Blocking and unblocking are atomic, throttled as sensitive mutations, and never
change balances or create ledger transactions. An idempotency key is not
confirmation; the future agent must separately confirm these write-risk
actions.
