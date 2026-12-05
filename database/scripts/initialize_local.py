"""Run the non-destructive local Bank Sahayak initialization workflow."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def run(label: str, command: list[str], env: dict[str, str] | None = None) -> None:
    print(f"[{label}]", " ".join(command))
    subprocess.run(command, cwd=ROOT, env=env, check=True)


def main() -> int:
    host = os.getenv("DB_HOST", "localhost").lower()
    if host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Refusing non-local database host.")
    if os.getenv("DB_NAME", "bank_sahayak") != "bank_sahayak":
        raise RuntimeError("Refusing to initialize a database other than bank_sahayak.")
    if not os.getenv("SEED_DB_USER"):
        raise RuntimeError("SEED_DB_USER is required for the separate local seed role.")
    if not os.getenv("TEST_DB_ADMIN_USER"):
        raise RuntimeError("TEST_DB_ADMIN_USER is required for isolated test database setup.")

    python = sys.executable
    script = ROOT / "database" / "scripts"
    run("ledger schema", [python, str(script / "initialize_schema.py")])
    run("Django migrations", [python, "manage.py", "migrate", "--noinput"])
    run("demo data", [python, str(script / "seed_demo_data.py")], os.environ.copy())
    run("cards and beneficiaries", [python, str(script / "seed_card_beneficiary_data.py")], os.environ.copy())
    run("schema verification", [python, str(script / "verify_schema.py")])
    run("demo verification", [python, str(script / "verify_demo_data.py")], os.environ.copy())
    run("feature verification", [python, str(script / "verify_card_beneficiary_data.py")], os.environ.copy())
    run("test database", [python, str(script / "prepare_test_database.py")], os.environ.copy())

    test_env = os.environ.copy()
    test_env["DJANGO_SETTINGS_MODULE"] = "config.test_settings"
    test_env["TEST_DB_NAME"] = "bank_sahayak_test"
    run("test Django migrations", [python, "manage.py", "migrate", "--noinput"], test_env)
    print("Local Bank Sahayak initialization completed without destructive operations.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        print(f"ERROR: initialization step failed with exit code {exc.returncode}", file=sys.stderr)
        raise SystemExit(exc.returncode or 2)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
