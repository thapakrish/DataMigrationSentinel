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
import time
from pathlib import Path

import boto3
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


def _stop_dms_task():
    """Stop the DMS replication task to simulate a pipeline failure."""
    task_arn = os.environ["DMS_REPLICATION_TASK_ARN"]
    region = os.getenv("AWS_REGION", "us-west-2")
    client = boto3.client("dms", region_name=region)

    status = client.describe_replication_tasks(
        Filters=[{"Name": "replication-task-arn", "Values": [task_arn]}]
    )["ReplicationTasks"][0]["Status"]

    if status != "running":
        print(f"  DMS task is already '{status}', skipping stop.")
        return

    print("  Stopping DMS task...")
    client.stop_replication_task(ReplicationTaskArn=task_arn)
    for _ in range(30):
        time.sleep(2)
        status = client.describe_replication_tasks(
            Filters=[{"Name": "replication-task-arn", "Values": [task_arn]}]
        )["ReplicationTasks"][0]["Status"]
        if status == "stopped":
            break
    print(f"  DMS task status: {status}")


@scenario("schema-drift", "Alter users.age INTEGER→VARCHAR(50) + stop DMS task")
def chaos_schema_drift(conn):
    with conn.cursor() as cur:
        cur.execute("ALTER TABLE users ALTER COLUMN age TYPE VARCHAR(50)")
    conn.commit()
    print("Done: users.age changed from INTEGER to VARCHAR(50)")
    _stop_dms_task()
    print("Pipeline is down. Agent should detect stopped task + schema mismatch.")


@scenario("drop-column", "Drop orders.discount column + stop DMS task")
def chaos_drop_column(conn):
    with conn.cursor() as cur:
        cur.execute("ALTER TABLE orders DROP COLUMN IF EXISTS discount")
    conn.commit()
    print("Done: orders.discount column dropped")
    _stop_dms_task()
    print("Pipeline is down. Agent should detect stopped task + missing column.")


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


def _start_dms_task():
    """Restart the DMS replication task with reload-target."""
    task_arn = os.environ["DMS_REPLICATION_TASK_ARN"]
    region = os.getenv("AWS_REGION", "us-west-2")
    client = boto3.client("dms", region_name=region)

    status = client.describe_replication_tasks(
        Filters=[{"Name": "replication-task-arn", "Values": [task_arn]}]
    )["ReplicationTasks"][0]["Status"]

    if status == "running":
        print("  DMS task is already running.")
        return

    if status != "stopped":
        print(f"  DMS task is '{status}', waiting for stopped...")
        for _ in range(30):
            time.sleep(2)
            status = client.describe_replication_tasks(
                Filters=[{"Name": "replication-task-arn", "Values": [task_arn]}]
            )["ReplicationTasks"][0]["Status"]
            if status == "stopped":
                break

    print("  Starting DMS task (reload-target)...")
    client.start_replication_task(
        ReplicationTaskArn=task_arn,
        StartReplicationTaskType="reload-target",
    )
    print("  DMS task starting.")


@scenario("reset", "Restore original schema/data and restart DMS task")
def chaos_reset(conn):
    if not SEED_SQL.exists():
        print(f"Error: seed.sql not found at {SEED_SQL}", file=sys.stderr)
        sys.exit(1)

    sql = SEED_SQL.read_text()
    with conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS transactions CASCADE")
        cur.execute("DROP TABLE IF EXISTS orders CASCADE")
        cur.execute("DROP TABLE IF EXISTS users CASCADE")
        cur.execute(sql)
    conn.commit()
    print("Done: schema and data restored to clean state")
    _start_dms_task()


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
