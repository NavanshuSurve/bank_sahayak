"""Safely initialize the approved local ledger schema without destructive SQL."""

from __future__ import annotations

import sys
from pathlib import Path

from verify_schema import EXPECTED_TABLES, connect, find_errors


ROOT = Path(__file__).resolve().parents[2]
SCHEMA_FILE = ROOT / "database" / "schema" / "001_ledger_schema.sql"


def existing_tables(conn) -> set[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename = ANY(%s)",
            (list(EXPECTED_TABLES),),
        )
        return {row[0] for row in cur.fetchall()}


def schema_body() -> str:
    lines = SCHEMA_FILE.read_text(encoding="utf-8").splitlines()
    if lines and lines[0].strip() == "BEGIN;":
        lines = lines[1:]
    if lines and lines[-1].strip() == "COMMIT;":
        lines = lines[:-1]
    return "\n".join(lines)


def main() -> int:
    with connect() as conn:
        present = existing_tables(conn)
        if present and present != EXPECTED_TABLES:
            missing = sorted(EXPECTED_TABLES - present)
            raise RuntimeError(
                "Partial ledger schema detected; refusing to modify it. "
                f"Missing: {missing}"
            )
        if present == EXPECTED_TABLES:
            errors = find_errors(conn)
            if errors:
                raise RuntimeError(
                    "Existing ledger schema is incompatible; refusing to modify it: "
                    + "; ".join(errors)
                )
            print("Compatible ledger schema already exists; no changes made.")
            return 0

        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(schema_body())

        errors = find_errors(conn)
        if errors:
            raise RuntimeError("Schema was created but failed verification: " + "; ".join(errors))
        print("Ledger schema initialized and verified.")
        return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
