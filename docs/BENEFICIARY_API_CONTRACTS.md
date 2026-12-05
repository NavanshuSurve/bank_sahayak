# Beneficiary API contracts

All endpoints require Django token authentication and filter ownership by the
authenticated customer's profile before retrieval or search. Beneficiary lists
use the standard bounded pagination envelope.

## `GET /api/beneficiaries/me/?search=<text>`

`search` is optional, max 100 characters, and performs deterministic
case-insensitive substring matching against `display_name` and `nickname`.
Unknown query parameters and empty search values are validation errors. Results
are ordered by display name, creation time, and UUID. Duplicate names remain
separate results; callers must not choose the first result.

Responses include a masked destination account, currency, `usable`, and
`unusable_reason`. Usability requires both beneficiary `ACTIVE` status and an
`ACTIVE` destination account.

## `GET /api/beneficiaries/{beneficiary_id}/`

Returns one owned beneficiary with masked destination information. Other
customers' beneficiaries return `404 RESOURCE_NOT_FOUND`.

## `GET /api/beneficiaries/{beneficiary_id}/resolve/`

This is a sensitive read for the trusted server-side banking adapter. For a
usable owned beneficiary it returns the exact destination account number,
currency, and `usable: true`. For an unusable beneficiary it returns no full
account number and uses `BENEFICIARY_INACTIVE` or
`DESTINATION_ACCOUNT_INACTIVE`. Responses send `Cache-Control: no-store` and
`Pragma: no-cache`.

The route is customer-token authenticated in the current prototype, not
FastAPI-exclusive. It performs no financial mutation and does not return the
destination customer's identity, balance, or transaction data. The future
agent must keep the value out of model prompts and ordinary browser responses.
