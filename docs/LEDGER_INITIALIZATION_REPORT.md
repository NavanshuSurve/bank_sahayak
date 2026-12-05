# Ledger schema initialization report

Date: 2026-12-04

Status: `LEDGER_SCHEMA_READY`

## Executive summary

Stages A–E of BS-BE-003B are complete. PostgreSQL 19.0 is a stable general
release and the dedicated local `bank_sahayak` database was empty before this
task. The existing
unmanaged Django models and application behavior were cross-checked, and a
model-derived prototype DDL has been prepared.

The approved DDL has been executed transactionally. No synthetic records were
inserted.

## PostgreSQL compatibility verification

- Server: PostgreSQL 19.0 (Postgres.app), ARM64.
- `server_version_num`: `190000`.
- Current administrative identity: local `postgres` database / local user.
- Application identity verified separately as `bank_sahayak_app`.
- PostgreSQL 19 was released on 2026-11-19 and is not a prerelease.
- psycopg 3.3.6 connects successfully.

## Existing schema findings

The target database contained no user tables before execution and matched the
approved dedicated local environment. The application role has local
connect/temp and public schema use/create privileges.

## Proposed schema

The proposed SQL is in:

`database/schema/001_ledger_schema.sql`

It creates only `customers`, `accounts`, `transactions`, `loans`, and
`service_requests`, in dependency order, with model-matching columns and
proposed query indexes. It does not create auth or other Django-managed tables.

## Compatibility and assumptions

Detailed mappings are in:

- `docs/LEDGER_SCHEMA_DESIGN.md`
- `docs/SCHEMA_COMPATIBILITY_MATRIX.md`
- `docs/LEDGER_SCHEMA_INVENTORY.md`

The reconstruction is explicitly synthetic/prototype. No status CHECKs,
balance CHECK, triggers, stored procedures, or generated UUID/timestamp values
were invented.

## Migration dependencies

The external schema must be created before Django applies `banking.0001_initial`
because the managed `CustomerProfile` table references `customers`. Django then
creates auth, admin, token, session, `CustomerProfile`, and idempotency tables.

This dependency was satisfied successfully.

## Transfer linkage finding

Transfers generate one `base_reference` in `banking/services.py` and write two
transaction references using that shared value with `-OUT` and `-IN` suffixes.
The existing test verifies the shared prefix using `rsplit("-", 1)[0]`.

This is the only linkage mechanism: there is no transfer ID or related-row
column. The pair can be associated by convention while both rows are present,
and the enclosing atomic operation prevents a half-written pair. Idempotency
retries replay the stored response and do not create new rows. However, the
database cannot enforce pair membership, and the linkage is weaker than an
explicit correlation key. The approved DDL is compatible with the existing
implementation; explicit transfer correlation is a future integrity-hardening
gap and was not added.

## Commands executed and outcomes

- PostgreSQL version query: passed.
- `server_version_num`: `190000`.
- Local table inventory: no user tables found.
- Role privilege inspection: passed; application role is not superuser.
- `SELECT 1` as application role: passed.
- Django database check: passed.
- Django `showmigrations`: passed.
- Django `migrate --plan`: passed; all migrations unapplied.
- `psql ... -f database/schema/001_ledger_schema.sql`: passed; five tables and
  four indexes created in one transaction.
- PostgreSQL catalog verification: passed for 42 columns, keys, foreign keys,
  uniqueness, precision/scale, nullability, and indexes.
- `python manage.py migrate`: passed; all Django migrations applied.
- `python manage.py makemigrations --check --dry-run`: passed; no changes.
- Read-only ORM queries: passed for all five unmanaged models and managed auth,
  token, CustomerProfile, and idempotency models.
- `python database/scripts/verify_schema.py`: passed.
- `python database/scripts/initialize_schema.py`: passed in no-op mode against
  the compatible existing schema.
- Repository/workspace/Git history search for original DDL: no resources found.

## Files created

- `database/README.md`
- `database/schema/001_ledger_schema.sql`
- `docs/LEDGER_SCHEMA_DESIGN.md`
- `docs/SCHEMA_COMPATIBILITY_MATRIX.md`
- `docs/LEDGER_INITIALIZATION_REPORT.md`
- `database/scripts/initialize_schema.py`
- `database/scripts/verify_schema.py`

No Django models, migrations, or business logic were changed. The approved
ledger schema and Django-managed tables now exist in the isolated local
database; no synthetic records were inserted.

## Security and rollback posture

- The target is local and dedicated.
- No credentials are included in committed files.
- The schema file has no destructive operations.
- The schema is wrapped in a transaction so an approved failed application can
  roll back where PostgreSQL supports transactional DDL.
- Application privileges and schema-owner privileges remain separate. The
  runtime role has no DELETE, superuser, role-creation, or database-creation
  privilege.

## Remaining limitations

- The schema is a prototype reconstruction, not authoritative original-bank
  DDL.
- No synthetic data or demo users exist yet.
- The current Django test runner does not provision unmanaged tables in its
  automatically created test database.
- Transfer linkage remains convention-based through reference-number prefixes.

The next task may prepare a separate test database/template strategy and then,
with approval, add repeatable synthetic seed data. Synthetic seeding was not
performed here.
