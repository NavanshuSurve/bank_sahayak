# Prototype ledger schema

`schema/001_ledger_schema.sql` is a model-derived reconstruction of the five
external ledger tables used by the existing Django application. It is not a
recovered copy of the original banking database.

The script deliberately contains no `IF NOT EXISTS`, `DROP`, `TRUNCATE`, demo
data, Django authentication tables, triggers, or stored procedures. Apply it
only to the dedicated local `bank_sahayak` database after the schema review
checkpoint has been approved.

Recommended execution sequence after approval:

1. Verify the database is local and empty or explicitly approved.
2. Apply the SQL as the schema owner/admin.
3. Grant the application role only the required DML privileges.
4. Verify tables, constraints, indexes, and numeric precision.
5. Run Django migrations; Django owns only its managed tables.

Synthetic data and repeatable seeding are intentionally out of scope for this
schema review.

## Verification and repeatable initialization

With the repository virtual environment active:

```bash
python database/scripts/verify_schema.py
python database/scripts/initialize_schema.py
```

Both scripts read the existing local `DB_*` configuration. They refuse a
non-local host or a database other than `bank_sahayak`. The verification script
is read-only. The initializer refuses partial or incompatible existing schemas;
re-running it against a compatible schema makes no changes. It does not seed
records, create Django-managed tables, or perform destructive operations.

On Windows, run the same commands with `.venv\\Scripts\\python.exe`.

## Isolated test database

The runtime role cannot create databases. Use a separately authorized local
administrative role to prepare the empty test database:

```bash
TEST_DB_ADMIN_USER="$(id -un)" \
  python database/scripts/prepare_test_database.py
DB_NAME=bank_sahayak_test \
  python manage.py migrate --noinput
```

On Windows PowerShell, set `TEST_DB_ADMIN_USER` to the authorized local
PostgreSQL role and run the same script with `.venv\\Scripts\\python.exe`.
The script refuses non-local configuration, never drops or truncates tables,
and does not insert synthetic records. It refuses partial or incompatible
existing ledger schemas. Tests must verify `DB_NAME=bank_sahayak_test` before
execution and use a separate test/admin role if database creation is needed.
