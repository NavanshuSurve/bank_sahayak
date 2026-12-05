"""Read-only verification for the model-derived Bank Sahayak ledger schema."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from dotenv import dotenv_values, load_dotenv


ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

EXPECTED_TABLES = {
    "customers",
    "accounts",
    "transactions",
    "loans",
    "service_requests",
}

EXPECTED_COLUMNS = {
    "customers": {
        "customer_id": ("uuid", None, None, None, "NO"),
        "customer_code": ("character varying", 20, None, None, "NO"),
        "full_name": ("character varying", 100, None, None, "NO"),
        "email": ("character varying", 150, None, None, "YES"),
        "phone": ("character varying", 20, None, None, "YES"),
        "city": ("character varying", 80, None, None, "YES"),
        "customer_status": ("character varying", 20, None, None, "NO"),
        "created_at": ("timestamp with time zone", None, None, None, "NO"),
    },
    "accounts": {
        "account_id": ("uuid", None, None, None, "NO"),
        "account_number": ("character varying", 24, None, None, "NO"),
        "customer_id": ("uuid", None, None, None, "NO"),
        "account_type": ("character varying", 20, None, None, "NO"),
        "balance": ("numeric", None, 14, 2, "NO"),
        "currency": ("character varying", 3, None, None, "NO"),
        "account_status": ("character varying", 20, None, None, "NO"),
        "opened_at": ("timestamp with time zone", None, None, None, "NO"),
    },
    "transactions": {
        "transaction_id": ("uuid", None, None, None, "NO"),
        "reference_number": ("character varying", 40, None, None, "NO"),
        "account_id": ("uuid", None, None, None, "NO"),
        "transaction_type": ("character varying", 20, None, None, "NO"),
        "amount": ("numeric", None, 14, 2, "NO"),
        "description": ("character varying", 250, None, None, "YES"),
        "transaction_status": ("character varying", 20, None, None, "NO"),
        "occurred_at": ("timestamp with time zone", None, None, None, "NO"),
    },
    "loans": {
        "loan_id": ("uuid", None, None, None, "NO"),
        "customer_id": ("uuid", None, None, None, "NO"),
        "loan_type": ("character varying", 30, None, None, "NO"),
        "principal_amount": ("numeric", None, 14, 2, "NO"),
        "annual_interest_rate": ("numeric", None, 5, 2, "NO"),
        "tenure_months": ("integer", None, 32, 0, "NO"),
        "outstanding_amount": ("numeric", None, 14, 2, "NO"),
        "loan_status": ("character varying", 20, None, None, "NO"),
        "created_at": ("timestamp with time zone", None, None, None, "NO"),
    },
    "service_requests": {
        "request_id": ("uuid", None, None, None, "NO"),
        "ticket_number": ("character varying", 30, None, None, "NO"),
        "customer_id": ("uuid", None, None, None, "NO"),
        "category": ("character varying", 40, None, None, "NO"),
        "description": ("text", None, None, None, "NO"),
        "priority": ("character varying", 10, None, None, "NO"),
        "status": ("character varying", 20, None, None, "NO"),
        "created_at": ("timestamp with time zone", None, None, None, "NO"),
        "updated_at": ("timestamp with time zone", None, None, None, "NO"),
    },
}

EXPECTED_INDEXES = {
    "accounts_customer_id_idx",
    "transactions_account_occurred_idx",
    "loans_customer_created_idx",
    "service_requests_customer_created_idx",
}

EXPECTED_CONSTRAINTS = {
    "customers_pkey",
    "customers_customer_code_key",
    "customers_email_key",
    "accounts_pkey",
    "accounts_account_number_key",
    "accounts_customer_fk",
    "transactions_pkey",
    "transactions_reference_number_key",
    "transactions_account_fk",
    "loans_pkey",
    "loans_customer_fk",
    "service_requests_pkey",
    "service_requests_ticket_number_key",
    "service_requests_customer_fk",
}


def db_config() -> dict[str, str]:
    file_values = dotenv_values(ROOT / ".env")
    values = {key: os.getenv(key, file_values.get(key)) for key in (
        "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT"
    )}
    return {
        "dbname": values["DB_NAME"] or "",
        "user": values["DB_USER"] or "",
        "password": values["DB_PASSWORD"] or "",
        "host": values["DB_HOST"] or "",
        "port": values["DB_PORT"] or "5432",
    }


def connect():
    config = db_config()
    host = config["host"].lower()
    if host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Refusing non-local database host.")
    if config["dbname"] != "bank_sahayak":
        raise RuntimeError("Refusing a database other than bank_sahayak.")
    return psycopg.connect(**config)


def find_errors(conn) -> list[str]:
    errors: list[str] = []
    with conn.cursor() as cur:
        cur.execute(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename = ANY(%s)",
            (list(EXPECTED_TABLES),),
        )
        tables = {row[0] for row in cur.fetchall()}
        missing_tables = EXPECTED_TABLES - tables
        if missing_tables:
            errors.append(f"Missing tables: {sorted(missing_tables)}")

        cur.execute(
            "SELECT table_name, column_name, data_type, character_maximum_length, "
            "numeric_precision, numeric_scale, is_nullable "
            "FROM information_schema.columns WHERE table_schema = 'public' "
            "AND table_name = ANY(%s)",
            (list(EXPECTED_TABLES),),
        )
        actual = {
            (row[0], row[1]): row[2:]
            for row in cur.fetchall()
        }
        for table, columns in EXPECTED_COLUMNS.items():
            for column, expected in columns.items():
                key = (table, column)
                if key not in actual:
                    errors.append(f"Missing column: {table}.{column}")
                    continue
                if actual[key] != expected:
                    errors.append(
                        f"Column mismatch {table}.{column}: "
                        f"expected {expected}, got {actual[key]}"
                    )
        expected_keys = {
            (table, column)
            for table, columns in EXPECTED_COLUMNS.items()
            for column in columns
        }
        for table, column in sorted(set(actual) - expected_keys):
            errors.append(f"Unexpected column: {table}.{column}")

        cur.execute(
            "SELECT indexname FROM pg_indexes WHERE schemaname = 'public'"
        )
        indexes = {row[0] for row in cur.fetchall()}
        for index in sorted(EXPECTED_INDEXES - indexes):
            errors.append(f"Missing index: {index}")

        cur.execute(
            "SELECT conname FROM pg_constraint "
            "WHERE connamespace = 'public'::regnamespace"
        )
        constraints = {row[0] for row in cur.fetchall()}
        for constraint in sorted(EXPECTED_CONSTRAINTS - constraints):
            errors.append(f"Missing foreign key: {constraint}")
    return errors


def verify() -> int:
    with connect() as conn:
        errors = find_errors(conn)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    print("Ledger schema is compatible with the approved model-derived contract.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(verify())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
