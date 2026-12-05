# External ledger schema inventory

This inventory is recovered from the Django unmanaged models under
`banking/`. No standalone SQL DDL or database dump was found, so items marked
“inferred” are application requirements rather than verified original database
constraints.

All five ledger models use `managed = False`; Django does not create or alter
their tables.

## `customers` — `Customers`

| Column | Django type | Nullability | Constraints / notes |
| --- | --- | --- | --- |
| `customer_id` | UUID | NOT NULL | Primary key |
| `customer_code` | varchar(20) | NOT NULL | Unique in model |
| `full_name` | varchar(100) | NOT NULL | — |
| `email` | varchar(150) | NULL | Unique in model; nullable |
| `phone` | varchar(20) | NULL | — |
| `city` | varchar(80) | NULL | — |
| `customer_status` | varchar(20) | NOT NULL | No choices declared |
| `created_at` | timestamp with time zone | NOT NULL | — |

No indexes or defaults are declared in the model. The application expects
`customer_code` to identify a customer and uses customer status for upstream
data, but does not declare allowed status values.

## `accounts` — `Accounts`

| Column | Django type | Nullability | Constraints / notes |
| --- | --- | --- | --- |
| `account_id` | UUID | NOT NULL | Primary key |
| `account_number` | varchar(24) | NOT NULL | Unique in model |
| `customer_id` | UUID foreign key | NOT NULL | References `customers.customer_id`; `DO_NOTHING`; related name `accounts` |
| `account_type` | varchar(20) | NOT NULL | No choices declared |
| `balance` | numeric(14,2) | NOT NULL | Monetary field |
| `currency` | varchar(3) | NOT NULL | Compared for transfer compatibility |
| `account_status` | varchar(20) | NOT NULL | Application treats `ACTIVE` as usable |
| `opened_at` | timestamp with time zone | NOT NULL | — |

The services also require positive amounts, active source/destination accounts,
and sufficient balance. These are application-level requirements, not recovered
database constraints.

## `transactions` — `Transactions`

| Column | Django type | Nullability | Constraints / notes |
| --- | --- | --- | --- |
| `transaction_id` | UUID | NOT NULL | Primary key |
| `reference_number` | varchar(40) | NOT NULL | Unique in model |
| `account_id` | UUID foreign key | NOT NULL | References `accounts.account_id`; `DO_NOTHING` |
| `transaction_type` | varchar(20) | NOT NULL | Services emit `DEPOSIT`, `WITHDRAWAL`, `TRANSFER_OUT`, `TRANSFER_IN` |
| `amount` | numeric(14,2) | NOT NULL | Monetary field |
| `description` | varchar(250) | NULL | — |
| `transaction_status` | varchar(20) | NOT NULL | Services emit `SUCCESS` |
| `occurred_at` | timestamp with time zone | NOT NULL | — |

The model declares descending default ordering by `occurred_at`; it declares no
database indexes or status/type choices.

## `loans` — `Loans`

| Column | Django type | Nullability | Constraints / notes |
| --- | --- | --- | --- |
| `loan_id` | UUID | NOT NULL | Primary key |
| `customer_id` | UUID foreign key | NOT NULL | References `customers.customer_id`; `DO_NOTHING` |
| `loan_type` | varchar(30) | NOT NULL | No choices declared |
| `principal_amount` | numeric(14,2) | NOT NULL | Monetary field |
| `annual_interest_rate` | numeric(5,2) | NOT NULL | Rate precision declared by model |
| `tenure_months` | integer | NOT NULL | — |
| `outstanding_amount` | numeric(14,2) | NOT NULL | Monetary field |
| `loan_status` | varchar(20) | NOT NULL | Creation serializer emits `PENDING` |
| `created_at` | timestamp with time zone | NOT NULL | — |

No defaults, indexes, or choices are declared.

## `service_requests` — `ServiceRequests`

| Column | Django type | Nullability | Constraints / notes |
| --- | --- | --- | --- |
| `request_id` | UUID | NOT NULL | Primary key |
| `ticket_number` | varchar(30) | NOT NULL | Unique in model |
| `customer_id` | UUID foreign key | NOT NULL | References `customers.customer_id`; `DO_NOTHING` |
| `category` | varchar(40) | NOT NULL | — |
| `description` | text | NOT NULL | — |
| `priority` | varchar(10) | NOT NULL | — |
| `status` | varchar(20) | NOT NULL | Creation serializer emits `OPEN` |
| `created_at` | timestamp with time zone | NOT NULL | — |
| `updated_at` | timestamp with time zone | NOT NULL | — |

The model declares descending default ordering by `created_at`, but no indexes,
defaults, or status choices.

## Django-managed dependencies

`CustomerProfile` is managed by Django and maps an auth user to one external
customer. Its foreign key requires `customers` to exist before the
`banking.0001_initial` migration can be applied successfully. Django also owns
`IdempotencyRecord`, which depends only on the Django auth user table.

## Verified, inferred, and unknown facts

- Verified from source: table names, model columns, Python/Django field types,
  declared lengths, UUID primary keys, declared uniqueness, relationships,
  monetary precision, unmanaged ownership, and application-emitted statuses.
- Inferred from code: active status value `ACTIVE`, successful transaction
  status `SUCCESS`, transaction types, positive monetary amounts, and the need
  for account/transaction/customer indexes for normal query patterns.
- Unknown without original DDL or database inspection: actual foreign-key
  actions and indexes, database-level check constraints, exact status domains,
  defaults, collation, ownership, grants, and whether nullable fields are
  physically nullable as modeled.
- Proposed improvements, not recovered schema: explicit check constraints,
  indexes for foreign keys and timestamps, and database-level status domains.
