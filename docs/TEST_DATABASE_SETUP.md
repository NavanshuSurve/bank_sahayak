# Isolated test database setup

The normal runtime role cannot create databases. The test database is
`bank_sahayak_test`, separate from the persistent development database
`bank_sahayak`.

## Preparation

Run the preparation script with a separately authorized local PostgreSQL role:

```bash
TEST_DB_ADMIN_USER="$(id -un)" \
  .venv/bin/python database/scripts/prepare_test_database.py
DB_NAME=bank_sahayak_test \
  .venv/bin/python manage.py migrate --noinput
DB_NAME=bank_sahayak_test \
  .venv/bin/python manage.py check --database default
```

The script creates the database only if absent, loads the approved external
ledger schema, grants the runtime role only the required local test privileges,
and refuses partial or incompatible schemas. It never drops, truncates, or
seeds records. Re-running it is a no-op for a compatible database.

On Windows PowerShell, set `TEST_DB_ADMIN_USER` to an authorized local
PostgreSQL role and use `.venv\\Scripts\\python.exe`.

## Test-runner strategy

The existing `python manage.py test` path creates a fresh Django test database
from managed migrations only. It does not create unmanaged ledger tables, and
`CustomerProfile` requires `customers` to exist. The existing
`verify_operations` command intentionally runs against the configured database
inside an outer rollback and must not be pointed at shared or production data.

For BS-BE-004, use a dedicated test database or template preloaded with the
approved ledger schema, then apply Django migrations. Use a test/admin role with
database-creation rights only for provisioning; never grant `CREATEDB` or
superuser to `bank_sahayak_app`. Tests must verify `DB_NAME` is
`bank_sahayak_test` or another explicitly isolated test database before running.

Because the ledger tables are unmanaged, test setup and cleanup must be explicit
and must use isolated database instances or transaction rollback. Do not use
`--keepdb` as a substitute for schema initialization.

`TestCase` is appropriate for most baseline tests because Django wraps each
test in transactions and the unmanaged fixture inserts participate in the same
database transaction. `TransactionTestCase` is required for real concurrent
connection behavior, but its normal flush lifecycle does not know about
unmanaged ledger tables; such tests must explicitly isolate or clean their
ledger fixtures. The financial integrity probe therefore targets only
`bank_sahayak_test` and performs explicit cleanup.

## Django test command

The dedicated settings and runner refuse the persistent development database,
verify the live database identity, and run migrations against the pre-provisioned
test database:

```bash
DJANGO_SETTINGS_MODULE=config.test_settings \
TEST_DB_NAME=bank_sahayak_test \
  .venv/bin/python manage.py test --verbosity=1
```

On Windows PowerShell, set the same variables and use
`.venv\\Scripts\\python.exe`. The runtime role retains no `CREATEDB` or
superuser privilege.

Managed-schema migrations that change Django-owned tables must be applied by
the authorized local database administrator, not the restricted test role:

```bash
TEST_DB_USER="$(id -un)" TEST_DB_PASSWORD="" \
TEST_DB_NAME=bank_sahayak_test DJANGO_SETTINGS_MODULE=config.test_settings \
  .venv/bin/python manage.py migrate --noinput
```

The BS-BE-006 PostgreSQL concurrency probes are isolated to the test database:

```bash
TEST_DB_ADMIN_USER="$(id -un)" \
  .venv/bin/python database/scripts/verify_idempotency_integrity.py
```
