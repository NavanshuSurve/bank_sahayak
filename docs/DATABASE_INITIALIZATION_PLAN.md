# Database initialization plan

This is a proposal only. It does not create or execute ledger tables.

## Phase 1 — recover the original ledger schema

1. Obtain the authoritative DDL or dump from the system that owns
   `customers`, `accounts`, `transactions`, `loans`, and `service_requests`.
2. Confirm PostgreSQL version compatibility and database ownership.
3. Compare the authoritative DDL with
   `docs/LEDGER_SCHEMA_INVENTORY.md` and the unmanaged Django models.
4. Record any differences in types, nullability, indexes, foreign keys,
   defaults, status constraints, and privileges.
5. Keep these tables externally owned and preserve `managed = False`.

## Phase 2 — initialize an isolated development database

1. Create a fresh local database and a dedicated non-superuser application
   role.
2. Apply the approved external ledger DDL as the schema owner/admin.
3. Insert only synthetic data: at least two customers with separate active
   accounts, sufficient balances, and representative transaction history.
4. Add synthetic loans and service requests after their customer rows exist.
5. Run Django migrations so auth tables, `CustomerProfile`, and
   `IdempotencyRecord` are created. `customers` must already exist for the
   `CustomerProfile` foreign key.
6. Run `create_demo_logins` to create customer logins and
   `create_deposit_admin` for a staff-only deposit account. Save generated
   credentials outside source control.
7. Verify ownership, balance, transaction, loan, and service-request reads.

## Repeatability and reset

The future initializer should be an explicit command or script with:

- a preflight check that the target database is local and explicitly named;
- a refusal to run against non-empty or unidentified databases;
- a transaction or staged failure handling for synthetic inserts;
- deterministic synthetic identifiers or an isolated seed namespace;
- an idempotent seed mode that updates only its own synthetic rows;
- a separate explicit reset mode requiring confirmation and targeting only the
  dedicated development database;
- no production credentials or real customer data.

## Testing layout

Use a separate test database with the approved external schema loaded before
running database-backed tests. The existing `verify_operations` command uses
the configured database inside an outer rollback and must not be run against a
shared or production database.

## Ownership boundary

The external schema owner creates and maintains the five ledger tables. Django
migrations create only Django-owned tables. No card or beneficiary schema is
proposed here.

## Current implementation status

The approved model-derived schema is now versioned at
`database/schema/001_ledger_schema.sql`. The local database has been initialized
and verified, Django migrations have been applied, and read-only ORM queries
against every unmanaged model succeed with empty results.

Repeatable tooling is available at:

- `database/scripts/verify_schema.py` — read-only compatibility check.
- `database/scripts/initialize_schema.py` — local-only, non-destructive
  initializer that refuses partial or incompatible schemas.
- `database/scripts/seed_demo_data.py` — transactional deterministic demo seed;
  requires an explicitly authorized local seed role.
- `database/scripts/verify_demo_data.py` — read-only fixture reconciliation.
- `database/scripts/prepare_test_database.py` — isolated test database/schema
  preparation without synthetic data.

The existing Django test runner is not a complete external-ledger initializer:
its normal test database would contain only Django-managed migrations, while
the unmanaged ledger tables would be absent. The runtime role also cannot create
test databases. BS-BE-004 should use a separately provisioned test database or
a template database loaded with the approved ledger DDL, with a test/admin role
separate from `bank_sahayak_app`.
