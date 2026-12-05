# Database setup report

Date: 2026-12-04

## Executive summary

Postgres.app was already installed and running. The local server is PostgreSQL
19.0 on ARM64, listening on localhost port 5432. An isolated `bank_sahayak`
database and dedicated non-superuser `bank_sahayak_app` role were created.

Django authenticates to the database and its system/database checks work. The
external ledger schema is still absent. Migrations were inspected but not
executed because the managed `CustomerProfile` table references the external
`customers` table.

## PostgreSQL installation and readiness

- Installation: Postgres.app, discovered through its running launch service.
- Server: PostgreSQL 19.0 (Postgres.app), ARM64.
- Listener: `::1:5432` and `127.0.0.1:5432` only.
- Data directory: `~/Library/Application Support/Postgres/var-19`.
- `pg_isready -h localhost -p 5432`: accepting connections.
- No Docker or unrelated system service was introduced.

## Database and role

- Database: `bank_sahayak`, newly created after confirming it was absent.
- Application role: `bank_sahayak_app`, newly created.
- Role attributes: login enabled, non-superuser, cannot create databases or
  roles, no inheritance.
- Application privileges: connect/temp on the database and usage/create on the
  public schema for isolated Django development.
- Password: stored only in ignored `.env`; intentionally omitted here.
- No banking ledger rows were inserted.

## Django connection results

- `SELECT 1`: passed.
- Authenticated identity query: passed as `bank_sahayak_app` against
  `bank_sahayak`.
- `python manage.py check --database default`: passed.
- `python manage.py showmigrations`: passed; all migrations are unapplied.
- `python manage.py migrate --plan`: passed and displayed the expected plan.
- `python manage.py migrate`: intentionally not run.

## Migration status

The plan includes Django auth/admin/contenttypes/session/token migrations and
`banking.0001_initial` plus `banking.0002_idempotencyrecord`. Although the
ledger model states are unmanaged, `banking.0001_initial` creates the managed
`CustomerProfile` model whose foreign key points to `customers`. Applying it
before the external table exists is unsafe and was therefore deferred.

## Schema and original resource availability

The complete model-derived inventory is in
`docs/LEDGER_SCHEMA_INVENTORY.md`. Search of the repository, the containing
BankShayak workspace, and Git history found no SQL DDL, dump, CSV, fixture, or
seed script. The original external schema is not available in this checkout.

## Files changed

- `.env` — local ignored credentials/configuration.
- `docs/POSTGRESQL_SETUP.md`
- `docs/LEDGER_SCHEMA_INVENTORY.md`
- `docs/DATABASE_INITIALIZATION_PLAN.md`
- `docs/DATABASE_SETUP_REPORT.md`

No banking models, transaction logic, endpoints, migrations, or unmanaged-table
ownership were changed.

## Security observations

- The database role is not a superuser and cannot create roles or databases.
- The password is not included in reports or tracked files.
- The database is bound to localhost.
- No unidentified or shared database was accessed.
- The committed Django development secret key and `DEBUG = True` remain known
  hardening items from the previous task.

## Remaining blockers

1. Obtain the authoritative external ledger DDL/schema owner confirmation.
2. Load the approved external schema into this isolated database.
3. Apply Django migrations after that prerequisite is satisfied.
4. Add a repeatable synthetic seed procedure and run isolated operation tests.

## Recommended next task

Recover or approve the external ledger DDL, load it into the dedicated local
database, then implement the repeatable synthetic initialization procedure
described in `DATABASE_INITIALIZATION_PLAN.md`.
