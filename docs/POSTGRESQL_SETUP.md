# Local PostgreSQL setup

This project uses a local PostgreSQL database for Django-owned tables and the
externally owned Bank Sahayak ledger. The verified development installation is
Postgres.app 2.18.23 running PostgreSQL 19.0 on macOS ARM64.

## macOS

Install Postgres.app or Homebrew PostgreSQL. Postgres.app is the installation
used for this environment. Start the server from the Postgres.app interface;
the verified server listens only on localhost at port 5432.

```bash
pg_isready -h localhost -p 5432
psql --version
```

The current data directory is managed by Postgres.app under:

```text
~/Library/Application Support/Postgres/var-19
```

Use Postgres.app to stop the server. If a stable PostgreSQL binary path is
available, `pg_ctl -D <data-directory> stop` is the equivalent controlled
shutdown. Do not terminate unrelated PostgreSQL instances.

## Windows

Install PostgreSQL 17 or later from the official installer, keep the default
local-only binding, and retain the default port 5432. Start and stop the
PostgreSQL service from Services, or use the PostgreSQL service controls. Verify
with:

```powershell
pg_isready -h localhost -p 5432
psql --version
```

## Database and role

The isolated development database is `bank_sahayak`. The application connects
as the dedicated non-superuser role `bank_sahayak_app`. Administrative database
creation is separate from application access. The role has local database
connect/temp privileges and schema create/use privileges required for Django
development migrations; it is not a superuser and cannot create roles or
databases.

Credentials are stored only in the ignored local `.env` file. Never copy them
into documentation or source control.

## Django configuration and checks

```bash
cp .env.example .env
# Set the local DB_PASSWORD in .env.
source .venv/bin/activate
python manage.py check --database default
python manage.py showmigrations
python manage.py migrate --plan
```

The external ledger tables must exist before applying migrations because the
managed `CustomerProfile` table references the unmanaged `customers` model.
Inspect the plan and provision the approved external schema first. Do not use
`--fake` to hide a missing-schema failure.
