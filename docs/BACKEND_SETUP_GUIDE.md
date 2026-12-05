# Local backend setup guide

This guide is the portable setup entry point. It supports macOS ARM64
development and prepares Windows x64 instructions; Windows execution was not
available for verification in this release.

## Fresh local workflow

1. Install Python 3.12.x, PostgreSQL 14+, and Git.
2. Create and activate `.venv`, then install `requirements.txt`.
3. Copy `.env.example` to `.env`; set a local `DJANGO_SECRET_KEY`, database
   values, and a generated `BANK_SAHAYAK_SERVICE_KEY`.
4. Set `SEED_DB_USER`/`SEED_DB_PASSWORD` to a separate local seed role and
   `TEST_DB_ADMIN_USER`/`TEST_DB_ADMIN_PASSWORD` to a local administrative role.
5. Run the non-destructive consolidated workflow:

   ```bash
   python database/scripts/initialize_local.py
   ```

   It verifies localhost, initializes only a compatible ledger schema, runs
   Django migrations, seeds repeatable demo records/cards/beneficiaries without
   resetting existing data, verifies both datasets, prepares the isolated test
   database, and migrates it.

6. Start the backend with `python manage.py runserver 127.0.0.1:8000`.
7. Check `/health/` and `/ready/` before integration.

The workflow is non-destructive by default and refuses partial/incompatible
schemas or non-local database hosts. Administrative credentials are never used
as runtime credentials.

## Verification

```bash
python -m pip check
python manage.py check --database default
python manage.py makemigrations --check --dry-run
DJANGO_SETTINGS_MODULE=config.test_settings TEST_DB_NAME=bank_sahayak_test \
  python manage.py test
```

See [WINDOWS_SETUP.md](WINDOWS_SETUP.md) for PowerShell equivalents and
[TEST_DATABASE_SETUP.md](TEST_DATABASE_SETUP.md) for isolated database details.
