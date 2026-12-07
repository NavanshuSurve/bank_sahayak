# BS-BE-008 card service design checkpoint

Status: `CARD_BENEFICIARY_SERVICES_READY_WITH_KNOWN_GAPS`

The approved design is implemented by migration
`banking.0004_bankcard_beneficiary` and the card service, serializers, views,
routes, tests, and additive seed tooling described below.

## Proposed model

Create a Django-managed `BankCard` model:

| Field | Type and rules |
| --- | --- |
| `card_id` | UUID primary key, generated server-side |
| `account` | Foreign key to unmanaged `banking.accounts.Accounts`, database column `account_id`, `PROTECT` at the Django layer |
| `card_last_four` | `CharField(max_length=4)` with a four-ASCII-digit validator |
| `card_label` | `CharField(max_length=80)`; customer-facing label, required |
| `card_type` | `CharField(max_length=12)`, currently `DEBIT` only |
| `status` | `CharField(max_length=12)`, `ACTIVE` or `BLOCKED` |
| `issued_at` | timezone-aware `DateTimeField` |
| `blocked_at` | nullable timezone-aware `DateTimeField` |
| `block_reason` | nullable `CharField(max_length=32)`; controlled values `LOST`, `STOLEN`, `DAMAGED`, `SUSPECTED_FRAUD`, `OTHER` |
| `created_at` | auto-created timestamp |
| `updated_at` | auto-updated timestamp |

No full card number, CVV, PIN, payment credential, or network token is stored.

## Constraints and indexes

- `card_id` is the only global card identifier.
- `card_last_four` is not globally unique.
- `UniqueConstraint(account, card_label)` prevents duplicate labels on one
  account while allowing the same label on different accounts.
- A database check constraint should restrict `card_type` to `DEBIT` and status
  to `ACTIVE`/`BLOCKED`; the application serializer uses the same choices.
- Add indexes on `(account, status)` and `(account, card_label)`.
- The account's customer is the sole ownership source; no duplicated customer
  column is introduced.
- `PROTECT` prevents deletion of an account while cards reference it; deleting
  a card would not delete or mutate the referenced account. Card deletion is
  not exposed by this task.

## Ownership and responses

Customer ownership is derived by joining `BankCard.account.customer` to the
authenticated user's `CustomerProfile`. List and detail queries always filter
through that relationship. Cross-customer detail access returns the existing
privacy-preserving not-found response.

Customer-facing responses contain `card_id`, `card_last_four`, `card_label`,
`card_type`, `status`, `issued_at`, `blocked_at`, and `block_reason`, plus a
masked account reference. They never contain a full card number or payment
credentials. Listing is bounded by the existing page-number pagination.

## Proposed endpoints

| Method and path | Auth | Result | Risk |
| --- | --- | --- | --- |
| `GET /api/cards/me/` | Authenticated customer | Paginated own cards; empty `results` is valid | Read |
| `GET /api/cards/{card_id}/` | Authenticated customer owner | One masked card; other customer appears not found | Read |
| `POST /api/cards/{card_id}/block/` | Authenticated customer owner | Blocked card representation, HTTP 200 | High-risk write |
| `POST /api/cards/{card_id}/unblock/` | Authenticated customer owner | Active card representation, HTTP 200 | High-risk write |

The block request is `{ "reason": "LOST" }`. Missing or unsupported reasons
return `VALIDATION_ERROR`. The unblock request has no body and clears the
blocking timestamp and reason when it restores the card to `ACTIVE`.

## Blocking and idempotency

Card blocking uses the existing `run_idempotent` wrapper inside one database
transaction. The server-side fingerprint includes operation `card_block`, the
exact `card_id`, and the normalized uppercase reason. It never includes a
client-supplied fingerprint, token, password, or secret.

The card row is selected with `select_for_update()`. Only `ACTIVE → BLOCKED` is
mutating; the timestamp and reason are written together. Exact retries replay
the stored response. A conflicting key returns the existing 409 idempotency
contract. An already blocked card submitted with a new key returns HTTP 409
`CARD_ALREADY_BLOCKED` without changing its original timestamp or reason.
Failure after the card update rolls back both the card change and the
idempotency record. A key is not confirmation; future voice confirmation stays
in the FastAPI guardrail layer.

Unblocking mirrors blocking with operation `card_unblock` and a fingerprint
built only from the exact `card_id`. The locked card moves from
`BLOCKED → ACTIVE`, clearing `blocked_at` and `block_reason` in the same update.
Exact retries replay the stored response, a conflicting key returns the 409
idempotency contract, and an already active card submitted with a new key
returns HTTP 409 `CARD_ALREADY_ACTIVE`.

## Synthetic fixture plan

Add approximately eight deterministic cards across the existing nine accounts:
active single-card and multi-card customers, one already-blocked card, one
customer with no cards, and a cross-customer access case. Fixture identifiers
must be deterministic and additive. The seed must refuse conflicting existing
states and must never overwrite a card blocked during a demonstration.

Implemented fixture count: 8 cards. Rerunning
`database/scripts/seed_card_beneficiary_data.py` creates zero duplicates and
preserves existing block metadata.

## Migration and testing impact

The migration would create only the managed `banking_bankcard` table and its
indexes/constraints. It would not modify the five external ledger tables or
existing financial rows. The migration must be applied by the authorized local
schema administrator to both dedicated development/test databases, then the
isolated runner must verify the table exists.

Tests should cover ownership, masking, empty and multiple lists, reason
validation, missing/invalid auth, block state changes, already-blocked behavior,
same/conflicting idempotency keys, concurrent duplicate blocking, injected
rollback, and absence of balance or transaction changes.

## Approval outcome

The approved implementation uses per-account card-label uniqueness, the five
specified block reasons, HTTP 409 for already-blocked new-key requests, and
`account_number_masked` with the `****` plus four-character suffix format.
