# Windows x64 setup

Prepared for the final demonstration laptop; not executed in this macOS-only
development environment.

Install Python 3.12.x and PostgreSQL 14+ locally, then open PowerShell:

```powershell
Set-Location C:\path\to\bank_sahayak
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
Copy-Item .env.example .env
```

Set local values in `.env`, including a generated `DJANGO_SECRET_KEY` and
`BANK_SAHAYAK_SERVICE_KEY`. Set `SEED_DB_USER` and `TEST_DB_ADMIN_USER` to
separate local PostgreSQL roles. Then run:

```powershell
python database\scripts\initialize_local.py
python manage.py runserver 127.0.0.1:8000
```

Verify `http://127.0.0.1:8000/health/` and `/ready/`. Run the isolated suite:

```powershell
$env:DJANGO_SETTINGS_MODULE = "config.test_settings"
$env:TEST_DB_NAME = "bank_sahayak_test"
python manage.py test
python manage.py spectacular --file docs\openapi.yaml --validate
```

The Python dependency set is platform-neutral and includes `psycopg[binary]`.
PostgreSQL service installation, firewall policy, GPU/AI stack, and FastAPI
integration are outside this backend release and must be verified separately
on the demonstration laptop.
