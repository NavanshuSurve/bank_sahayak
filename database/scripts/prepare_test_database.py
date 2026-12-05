"""Prepare an isolated local PostgreSQL test database without test data."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from dotenv import dotenv_values, load_dotenv
from psycopg import sql

from initialize_schema import schema_body
from verify_schema import EXPECTED_TABLES, find_errors


ROOT = Path(__file__).resolve().parents[2]
TEST_DB = "bank_sahayak_test"
load_dotenv(ROOT / ".env")


def config(dbname: str, user: str, password: str | None) -> dict:
    return {
        "dbname": dbname,
        "user": user,
        "password": password or "",
        "host": os.getenv("DB_HOST", "localhost"),
        "port": os.getenv("DB_PORT", "5432"),
    }


def require_local() -> None:
    if os.getenv("DB_HOST", "localhost").lower() not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Refusing a non-local test database host.")
    if os.getenv("DB_NAME", "bank_sahayak") == TEST_DB:
        raise RuntimeError("The development DB_NAME must not already be the test database.")


def tables(conn) -> set[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename = ANY(%s)",
            (list(EXPECTED_TABLES),),
        )
        return {row[0] for row in cur.fetchall()}


def main() -> int:
    require_local()
    admin_user = os.getenv("TEST_DB_ADMIN_USER") or os.getenv("SEED_DB_USER")
    if not admin_user:
        raise RuntimeError(
            "TEST_DB_ADMIN_USER is required; use a separately authorized local role."
        )
    admin_password = os.getenv("TEST_DB_ADMIN_PASSWORD") or os.getenv("SEED_DB_PASSWORD")
    app_user = dotenv_values(ROOT / ".env").get("TEST_DB_USER") or "bank_sahayak_test_app"

    admin_conn = psycopg.connect(**config("postgres", admin_user, admin_password))
    admin_conn.autocommit = True
    with admin_conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB,))
        exists = cur.fetchone() is not None
        if not exists:
            cur.execute(
                sql.SQL("CREATE DATABASE {} OWNER {}")
                .format(sql.Identifier(TEST_DB), sql.Identifier(admin_user))
            )
            print(f"Created isolated database {TEST_DB}.")
        else:
            print(f"Database {TEST_DB} already exists; inspecting without reset.")
        cur.execute(
            sql.SQL("GRANT CONNECT, TEMPORARY ON DATABASE {} TO {}")
            .format(sql.Identifier(TEST_DB), sql.Identifier(app_user))
        )
    admin_conn.close()

    with psycopg.connect(**config(TEST_DB, admin_user, admin_password)) as conn:
        present = tables(conn)
        if present and present != EXPECTED_TABLES:
            raise RuntimeError(
                "Partial test ledger schema detected; refusing to modify it. "
                f"Missing: {sorted(EXPECTED_TABLES - present)}"
            )
        if not present:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(schema_body())
            print("Created test ledger schema.")
        elif find_errors(conn):
            raise RuntimeError("Existing test ledger schema is incompatible.")
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}")
                .format(sql.Identifier(app_user))
            )
            cur.execute(
                sql.SQL("GRANT SELECT, INSERT, UPDATE, REFERENCES ON TABLE public.customers TO {}")
                .format(sql.Identifier(app_user))
            )
            cur.execute(
                sql.SQL("GRANT SELECT, INSERT, UPDATE, REFERENCES ON TABLE "
                        "public.accounts, public.transactions, public.loans, "
                        "public.service_requests TO {}")
                .format(sql.Identifier(app_user))
            )
            cur.execute(
                sql.SQL("GRANT REFERENCES ON TABLE public.customers TO {}")
                .format(sql.Identifier(app_user))
            )
            cur.execute(
                sql.SQL("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO {}")
                .format(sql.Identifier(app_user))
            )
            cur.execute(
                sql.SQL("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO {}")
                .format(sql.Identifier(app_user))
            )
            cur.execute(
                sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL PRIVILEGES ON TABLES TO {}")
                .format(sql.Identifier(app_user))
            )
            cur.execute(
                sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL PRIVILEGES ON SEQUENCES TO {}")
                .format(sql.Identifier(app_user))
            )
        if find_errors(conn):
            raise RuntimeError("Test ledger schema failed compatibility verification.")
    print("Test database ledger schema is ready; Django migrations remain to be applied.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
