"""Chaos engineering script for DMS Sentinel.

Connects to the source PostgreSQL database and introduces breaking changes
to test the agent's ability to detect, diagnose, and remediate failures.

Usage:
    uv run python chaos.py schema-drift
    uv run python chaos.py drop-column
    uv run python chaos.py bad-data
    uv run python chaos.py reset
    uv run python chaos.py --list
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

SEED_SQL = Path(__file__).resolve().parent / "infra" / "seed.sql"


def _connect():
    return psycopg2.connect(
        host=os.environ["RDS_ENDPOINT"],
        port=int(os.getenv("RDS_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "sentinel"),
        user=os.getenv("DB_USERNAME", "sentinel_admin"),
        password=os.environ["DB_PASSWORD"],
        sslmode="require",
    )


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------

SCENARIOS: dict[str, dict] = {}


def scenario(name: str, description: str):
    def decorator(fn):
        SCENARIOS[name] = {"fn": fn, "description": description}
        return fn
    return decorator


@scenario("schema-drift", "Alter users.age from INTEGER to VARCHAR(50) — breaks DMS CDC type mapping")
def chaos_schema_drift(conn):
    with conn.cursor() as cur:
        cur.execute("ALTER TABLE users ALTER COLUMN age TYPE VARCHAR(50)")
    conn.commit()
    print("Done: users.age changed from INTEGER to VARCHAR(50)")
    print("DMS CDC will fail on type mismatch for the 'users' table.")


@scenario("drop-column", "Drop orders.discount column — DMS can't find expected column")
def chaos_drop_column(conn):
    with conn.cursor() as cur:
        cur.execute("ALTER TABLE orders DROP COLUMN IF EXISTS discount")
    conn.commit()
    print("Done: orders.discount column dropped")
    print("DMS CDC will fail when it tries to replicate the missing column.")


@scenario("bad-data", "Insert rows with NULLs in NOT NULL fields and oversized strings")
def chaos_bad_data(conn):
    with conn.cursor() as cur:
        # Disable NOT NULL constraint temporarily to insert bad data
        cur.execute("ALTER TABLE users ALTER COLUMN name DROP NOT NULL")
        cur.execute("ALTER TABLE users ALTER COLUMN email DROP NOT NULL")
        cur.execute(
            "INSERT INTO users (name, email, age) VALUES (NULL, NULL, 999)"
        )
        cur.execute(
            "INSERT INTO orders (user_id, amount, status) "
            "VALUES (1, 99999999.99, %s)",
            ("x" * 500,),
        )
    conn.commit()
    print("Done: inserted rows with NULL names/emails and oversized status string")
    print("DMS CDC may fail on data validation or LOB size limits.")


@scenario("reset", "Restore original schema and data by re-running seed.sql")
def chaos_reset(conn):
    if not SEED_SQL.exists():
        print(f"Error: seed.sql not found at {SEED_SQL}", file=sys.stderr)
        sys.exit(1)

    sql = SEED_SQL.read_text()
    with conn.cursor() as cur:
        # Drop and recreate tables to fully reset schema changes
        cur.execute("DROP TABLE IF EXISTS transactions CASCADE")
        cur.execute("DROP TABLE IF EXISTS orders CASCADE")
        cur.execute("DROP TABLE IF EXISTS users CASCADE")
        cur.execute(sql)
    conn.commit()
    print("Done: schema and data restored to clean state")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Chaos engineering for DMS Sentinel"
    )
    parser.add_argument(
        "scenario",
        nargs="?",
        choices=list(SCENARIOS.keys()),
        help="Chaos scenario to run",
    )
    parser.add_argument(
        "--list", action="store_true", help="List available scenarios"
    )
    args = parser.parse_args()

    if args.list or not args.scenario:
        print("Available scenarios:\n")
        for name, info in SCENARIOS.items():
            print(f"  {name:20s} {info['description']}")
        print(f"\nUsage: python chaos.py <scenario>")
        return

    print(f"Running chaos scenario: {args.scenario}")
    conn = _connect()
    try:
        SCENARIOS[args.scenario]["fn"](conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
