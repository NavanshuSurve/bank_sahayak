# Bank Sahayak backend environment setup

These instructions configure only the existing Django backend. The ledger
tables are externally owned and are not created by Django migrations.

## Requirements

- Python 3.12.x. The verified interpreter for this setup is Python 3.12.12.
- PostgreSQL 14 or newer, with a local development database named
  `bank_sahayak`.
- Git.

The application dependencies are pinned in `requirements.txt`.

## macOS (Apple Silicon or Intel)

Install Python 3.12 with Homebrew, or install it from python.org. Then run:

```bash
cd /path/to/bank_sahayak
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

If Python 3.12 is not already installed, the setup used for this report is:

```bash
python3 -m pip install --user uv==0.9.17
uv python install 3.12.12
uv venv --python 3.12.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
uv pip check --python .venv/bin/python
```

## Windows (x64)

Install Python 3.12 from python.org and PostgreSQL from postgresql.org, then
run in PowerShell:

```powershell
Set-Location C:\path\to\bank_sahayak
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

## Environment variables

Copy `.env.example` to `.env` and set the local PostgreSQL password:

```bash
cp .env.example .env
```

The database variables are `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and
`DB_PORT`. AI variables are optional unless `/api/ai/chat/` is used.

`DJANGO_SECRET_KEY` is consumed from `.env` and must be generated locally.
`BANK_SAHAYAK_SERVICE_KEY` is a second ignored local secret for the trusted
FastAPI adapter; protected integration routes fail closed when it is missing.

## PostgreSQL prerequisite

Start a dedicated local PostgreSQL server and create the development database.
Do not point `.env` at a shared or production database. Before running Django
commands that access the database, verify the server locally:

```bash
pg_isready -h localhost -p 5432
```

The repository does not contain the externally managed ledger DDL or seed
data. Therefore `customers`, `accounts`, `transactions`, `loans`, and
`service_requests` must be provisioned separately before banking operations can
run. Do not replace them with Django-managed tables.

## Consolidated initialization

For a fresh local installation, after configuring the separate seed and test
administrative roles, run:

```bash
python database/scripts/initialize_local.py
```

The workflow is local-only, non-destructive, repeatable, and prepares the
development ledger, Django-managed tables, synthetic data, cards,
beneficiaries, and isolated test database. Windows PowerShell uses the same
script with `python` from the activated `.venv`.

## Django initialization checks

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py showmigrations
```

`migrate` creates only Django-owned tables such as authentication,
`banking_customerprofile`, and `banking_idempotencyrecord`; it does not create
the external ledger tables.

Do not run `verify_operations` until an isolated synthetic development database
with the external schema has been provisioned.
