# BS-BE-008 beneficiary service design checkpoint

Status: `CARD_BENEFICIARY_SERVICES_READY_WITH_KNOWN_GAPS`

The approved design is implemented by migration
`banking.0004_bankcard_beneficiary` and the beneficiary service, serializers,
views, routes, tests, and additive seed tooling described below.

## Proposed model

Create a Django-managed `Beneficiary` model:

| Field | Type and rules |
| --- | --- |
| `beneficiary_id` | UUID primary key, generated server-side |
| `owner_customer` | Foreign key to unmanaged `banking.models.Customers`, database column `customer_id`, `PROTECT` |
| `destination_account` | Foreign key to unmanaged `banking.accounts.Accounts`, database column `destination_account_id`, `PROTECT` |
| `display_name` | `CharField(max_length=100)`, required |
| `nickname` | nullable/blank `CharField(max_length=100)` |
| `status` | `CharField(max_length=12)`, `ACTIVE` or `INACTIVE` |
| `created_at` | auto-created timestamp |
| `updated_at` | auto-updated timestamp |

The destination is a foreign key to an existing local account. No free-form
account number is authoritative, and no IFSC, UPI, external-bank, or payment
network data is stored.

## Constraints and indexes

- `UniqueConstraint(owner_customer, destination_account)` prevents duplicate
  registry entries for one owner and destination while allowing the same
  destination under different customers.
- Beneficiary names are not globally or owner-uniquely constrained; distinct
  beneficiaries may share a display name or nickname.
- A database check constraint should restrict status to `ACTIVE`/`INACTIVE`.
- Add indexes on `(owner_customer, status)` and `(owner_customer, display_name)`.
- `PROTECT` prevents deletion of a referenced customer or account while a
  beneficiary points to it; deleting a beneficiary would not delete or mutate
  the referenced ledger record.

## Ownership and usability

The owner is always derived from the authenticated user's `CustomerProfile`.
Every list, search, detail, and resolution query filters by that owner before
any name matching. The destination account remains a trusted local account
relationship, even when it belongs to another customer.

A beneficiary is `usable` only when its own status is `ACTIVE` and the linked
destination account has `account_status == ACTIVE`. An inactive beneficiary or
inactive destination is returned with an explicit unusable state for
explanation, but is never automatically selected or transferred. The existing
transfer service independently rechecks account ownership, active status,
currency compatibility, and available funds.

## Proposed endpoints

| Method and path | Auth | Result | Risk |
| --- | --- | --- | --- |
| `GET /api/beneficiaries/me/` | Authenticated customer | Paginated own beneficiaries; optional validated `search` | Read |
| `GET /api/beneficiaries/{beneficiary_id}/` | Authenticated customer owner | One beneficiary with masked destination reference and usability state | Read |
| `GET /api/beneficiaries/{beneficiary_id}/resolve/` | Authenticated customer owner, server-side orchestration use only | Exact trusted destination account identifier plus usability state | Read-sensitive |

The `search` parameter performs deterministic case-insensitive substring
matching against `display_name` and `nickname`, with a maximum length of 100
characters and the standard pagination bound. It is not fuzzy matching. All
matches are returned in deterministic name/time/UUID order. Duplicate names
remain duplicate results; the caller must ask for clarification rather than
selecting the first result.

The approved `/resolve/` route returns the exact existing `account_number` for
an authenticated owner, with `Cache-Control: no-store` and `Pragma: no-cache`.
It is a sensitive customer-token API in the current prototype, not an
exclusive FastAPI-only route. The future FastAPI layer retains tokens
server-side and must not expose this full routing value to browsers or model
prompts. Stronger service-level restriction is a future integration concern.

No beneficiary creation, editing, deletion, transfer execution, or LLM name
matching is included.

## Synthetic fixture plan

Add approximately ten deterministic beneficiaries across the existing five
customers and nine accounts: unique names, duplicate spoken/display names
pointing to different accounts, nickname matches, an inactive beneficiary, an
inactive destination-account case where available, cross-customer access, and
one customer with no beneficiaries. The additive seed must refuse conflicting
existing rows and must not overwrite demonstration state.

Implemented fixture count: 10 beneficiaries. Rerunning
`database/scripts/seed_card_beneficiary_data.py` creates zero duplicates and
preserves existing beneficiary state.

## Migration and testing impact

The migration would create only the managed `banking_beneficiary` table and
its indexes/constraints. It would not modify any external ledger table or
financial record. Both development and test databases require the migration,
applied by the local schema administrator, and the isolated runner must verify
the new tables before feature tests.

Tests should cover owner filtering, empty/multiple lists, exact/case-insensitive
and nickname search, duplicate-name ambiguity, inactive states, bounded
responses, cross-customer privacy, trusted resolution, no financial writes,
and independent transfer rejection for invalid/inactive destinations.

## Security considerations

1. Full account numbers are sensitive routing data and must not enter model
   prompts or ordinary UI logs.
2. The existing customer token remains the authentication mechanism.
3. Beneficiary lookup does not prove user confirmation and never executes a
   transfer.
4. The dedicated resolution route is sensitive and customer-token accessible
   in this prototype; it is not falsely described as FastAPI-only.
