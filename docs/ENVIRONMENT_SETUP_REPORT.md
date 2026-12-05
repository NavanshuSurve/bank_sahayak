# Environment setup report

Date: 2026-12-04

## Executive summary

The Python environment is ready and the Django application imports cleanly.
The repository-local `.venv` uses Python 3.12.12 on Apple Silicon, and all
declared dependencies pass consistency checks. PostgreSQL is not installed or
running on this machine, so database-backed checks and full banking operation
verification remain blocked.

Status: `ENVIRONMENT_READY_DATABASE_BLOCKED`

## Environment before setup

- OS: macOS 27.0.1, Darwin 27.0.0.
- Architecture: `arm64`.
- Python: system Python 3.9.6 only.
- Homebrew: unavailable.
- uv: unavailable initially; installed user-locally as `uv 0.9.17`.
- pyenv: unavailable.
- Git: 2.54.0.
- PostgreSQL client/server: `psql`, `postgres`, and `pg_isready` unavailable.
- Existing repository virtual environment: none.
- Disk: 140 GiB available on the repository volume.
- Initial Git status had existing untracked `.DS_Store` and `AGENT.md`; neither
  was modified or removed.

## Environment after setup

- Python 3.12.12 installed through uv's user-local interpreter store.
- Repository-local `.venv` created and seeded with pip 26.3.
- Platform: macOS ARM64.
- Project dependencies installed from `requirements.txt`.
- `.venv` remains ignored by Git.

## Verified dependency versions

- Django 6.1.2
- Django REST Framework 3.18.3
- drf-spectacular 0.30.0
- litellm 1.111.0
- psycopg 3.3.6
- python-dotenv 1.2.4

The documented Django and DRF versions were available and installed together
successfully under Python 3.12.12. No FastAPI, Ollama, speech, LangChain, or
agent-orchestration dependencies were added.

## Commands and outcomes

| Command | Outcome |
| --- | --- |
| `uv python install 3.12.12` | Passed; CPython 3.12.12 installed for macOS ARM64 |
| `uv venv --python 3.12.12 .venv` | Passed |
| `uv pip install --python .venv/bin/python -r requirements.txt` | Passed |
| `uv pip check --python .venv/bin/python` | Passed; all 70 installed packages compatible |
| `.venv/bin/python manage.py check` | Passed; no system-check issues |
| `.venv/bin/python manage.py makemigrations --check --dry-run` | Passed with no changes; emitted a database connection warning |
| `.venv/bin/python manage.py showmigrations` | Blocked; localhost PostgreSQL refused connection |
| `pg_isready -h localhost -p 5432` | Blocked; PostgreSQL client not installed |

LiteLLM emitted a non-fatal warning while importing because its optional remote
model-cost refresh timed out; it fell back to its local data.

## PostgreSQL readiness

`config/settings.py` defaults to a local PostgreSQL database named
`bank_sahayak`, user `postgres`, host `localhost`, and port `5432`; values can
be overridden with `DB_*` environment variables. No local PostgreSQL client or
server was found, and Django received connection-refused errors from both
`::1` and `127.0.0.1` on port 5432.

No database was created or modified.

## External schema findings

The unmanaged models identify these external tables:

| Table | Primary key | Important relationships | Monetary precision |
| --- | --- | --- | --- |
| `customers` | `customer_id` UUID | none in model | none |
| `accounts` | `account_id` UUID | `customer_id` → `customers` | `DECIMAL(14,2)` |
| `transactions` | `transaction_id` UUID | `account_id` → `accounts` | `DECIMAL(14,2)` |
| `loans` | `loan_id` UUID | `customer_id` → `customers` | principal/outstanding `DECIMAL(14,2)`; rate `DECIMAL(5,2)` |
| `service_requests` | `request_id` UUID | `customer_id` → `customers` | none |

The models also declare uniqueness for customer code/email where applicable,
account number, transaction reference, and service-request ticket number.
The repository contains no SQL DDL, dump, or seed script, so database-level
constraints, indexes, exact nullability, and existing status-value constraints
cannot be verified from this checkout alone. The `managed=False` ownership was
not changed.

## Files created or modified

- `requirements.txt`
- `.env.example`
- `.gitignore` — added common local/cache exclusions; preserved existing rules
- `docs/ENVIRONMENT_SETUP.md`
- `docs/ENVIRONMENT_SETUP_REPORT.md`

No banking models, transaction logic, endpoints, migrations, or tests were
changed.

## Security observations

- Database passwords and AI keys remain environment-only.
- `.env`, `.venv`, and generated credentials remain ignored.
- `config/settings.py` still contains a committed development `SECRET_KEY` and
  `DEBUG = True`; this was documented but not refactored in this environment
  task.
- No real customer data or database credentials were accessed.

## Remaining blockers

1. Install/start a dedicated local PostgreSQL instance.
2. Obtain or approve the externally owned ledger schema and synthetic seed
   procedure.
3. Configure a local `.env` without committing it.
4. Re-run `showmigrations`, `migrate`, and isolated backend verification only
   after the database/schema is confirmed safe.

## Recommended next implementation task

Provision and document an isolated synthetic PostgreSQL development database,
including an approved schema/seed ownership decision for the unmanaged ledger
tables. Do not create replacement card or beneficiary tables until that decision
is explicit.
