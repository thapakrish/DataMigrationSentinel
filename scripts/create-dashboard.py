"""Create a Datadog dashboard for DMS Sentinel.

Requires DATADOG_API_KEY and DATADOG_APP_KEY in the root .env file.
Deletes any existing dashboard with the same title before creating.

Usage:
    uv run python scripts/create-dashboard.py
"""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

TITLE = "DMS Sentinel — Pipeline & Agent Observability"

DASHBOARD_PAYLOAD = {
    "title": TITLE,
    "description": (
        "Monitors the Aurora PostgreSQL -> DMS (CDC) -> S3 Parquet pipeline "
        "and the DMS Sentinel AI agent's Bedrock/Claude reasoning traces."
    ),
    "layout_type": "ordered",
    "widgets": [
        # ── DMS Pipeline Health ──────────────────────────────────────
        {
            "definition": {
                "title": "DMS Pipeline Health",
                "show_title": True,
                "type": "group",
                "layout_type": "ordered",
                "widgets": [
                    # KPI row
                    {
                        "definition": {
                            "type": "query_value",
                            "title": "CDC Source Latency (s)",
                            "requests": [
                                {
                                    "queries": [{"data_source": "metrics", "name": "query1", "query": "avg:aws.dms.cdclatency_source{*}"}],
                                    "response_format": "scalar",
                                    "formulas": [{"formula": "query1"}],
                                }
                            ],
                            "autoscale": True,
                            "precision": 1,
                        },
                        "layout": {"x": 0, "y": 0, "width": 3, "height": 2},
                    },
                    {
                        "definition": {
                            "type": "query_value",
                            "title": "CDC Target Latency (s)",
                            "requests": [
                                {
                                    "queries": [{"data_source": "metrics", "name": "query1", "query": "avg:aws.dms.cdclatency_target{*}"}],
                                    "response_format": "scalar",
                                    "formulas": [{"formula": "query1"}],
                                }
                            ],
                            "autoscale": True,
                            "precision": 1,
                        },
                        "layout": {"x": 3, "y": 0, "width": 3, "height": 2},
                    },
                    {
                        "definition": {
                            "type": "query_value",
                            "title": "CDC Throughput (rows/s)",
                            "requests": [
                                {
                                    "queries": [{"data_source": "metrics", "name": "query1", "query": "avg:aws.dms.cdcthroughput_rows_source{*}"}],
                                    "response_format": "scalar",
                                    "formulas": [{"formula": "query1"}],
                                }
                            ],
                            "autoscale": True,
                            "precision": 1,
                        },
                        "layout": {"x": 6, "y": 0, "width": 3, "height": 2},
                    },
                    {
                        "definition": {
                            "type": "query_value",
                            "title": "CDC Incoming Changes",
                            "requests": [
                                {
                                    "queries": [{"data_source": "metrics", "name": "query1", "query": "sum:aws.dms.cdcincoming_changes{*}"}],
                                    "response_format": "scalar",
                                    "formulas": [{"formula": "query1"}],
                                }
                            ],
                            "autoscale": True,
                            "precision": 0,
                        },
                        "layout": {"x": 9, "y": 0, "width": 3, "height": 2},
                    },
                    # Timeseries row
                    {
                        "definition": {
                            "type": "timeseries",
                            "title": "CDC Latency Over Time",
                            "requests": [
                                {
                                    "queries": [
                                        {"data_source": "metrics", "name": "source", "query": "avg:aws.dms.cdclatency_source{*}"},
                                        {"data_source": "metrics", "name": "target", "query": "avg:aws.dms.cdclatency_target{*}"},
                                    ],
                                    "response_format": "timeseries",
                                    "formulas": [
                                        {"formula": "source", "alias": "Source Latency"},
                                        {"formula": "target", "alias": "Target Latency"},
                                    ],
                                    "display_type": "line",
                                }
                            ],
                            "yaxis": {"include_zero": True},
                        },
                        "layout": {"x": 0, "y": 2, "width": 6, "height": 3},
                    },
                    {
                        "definition": {
                            "type": "timeseries",
                            "title": "CDC Throughput Over Time",
                            "requests": [
                                {
                                    "queries": [
                                        {"data_source": "metrics", "name": "src", "query": "avg:aws.dms.cdcthroughput_rows_source{*}"},
                                        {"data_source": "metrics", "name": "tgt", "query": "avg:aws.dms.cdcthroughput_rows_target{*}"},
                                    ],
                                    "response_format": "timeseries",
                                    "formulas": [
                                        {"formula": "src", "alias": "Source Rows/s"},
                                        {"formula": "tgt", "alias": "Target Rows/s"},
                                    ],
                                    "display_type": "line",
                                }
                            ],
                            "yaxis": {"include_zero": True},
                        },
                        "layout": {"x": 6, "y": 2, "width": 6, "height": 3},
                    },
                ],
            },
        },
        # ── Agent LLM Observability ──────────────────────────────────
        {
            "definition": {
                "title": "Agent LLM Observability (ddtrace)",
                "show_title": True,
                "type": "group",
                "layout_type": "ordered",
                "widgets": [
                    {
                        "definition": {
                            "type": "timeseries",
                            "title": "Bedrock Invocation Latency",
                            "requests": [
                                {
                                    "queries": [{"data_source": "metrics", "name": "query1", "query": "avg:trace.bedrock.request.duration{service:dms-sentinel}"}],
                                    "response_format": "timeseries",
                                    "formulas": [{"formula": "query1"}],
                                    "display_type": "line",
                                }
                            ],
                            "yaxis": {"include_zero": True},
                        },
                        "layout": {"x": 0, "y": 0, "width": 6, "height": 3},
                    },
                    {
                        "definition": {
                            "type": "timeseries",
                            "title": "Bedrock Token Usage",
                            "requests": [
                                {
                                    "queries": [
                                        {"data_source": "metrics", "name": "inp", "query": "sum:trace.bedrock.request.input_tokens{service:dms-sentinel}.as_count()"},
                                        {"data_source": "metrics", "name": "out", "query": "sum:trace.bedrock.request.output_tokens{service:dms-sentinel}.as_count()"},
                                    ],
                                    "response_format": "timeseries",
                                    "formulas": [
                                        {"formula": "inp", "alias": "Input Tokens"},
                                        {"formula": "out", "alias": "Output Tokens"},
                                    ],
                                    "display_type": "bars",
                                }
                            ],
                            "yaxis": {"include_zero": True},
                        },
                        "layout": {"x": 6, "y": 0, "width": 6, "height": 3},
                    },
                ],
            },
        },
        # ── DMS & Agent Logs ─────────────────────────────────────────
        {
            "definition": {
                "title": "DMS & Agent Logs",
                "show_title": True,
                "type": "group",
                "layout_type": "ordered",
                "widgets": [
                    {
                        "definition": {
                            "type": "log_stream",
                            "title": "Recent DMS Logs",
                            "query": "source:dms OR service:dms-sentinel",
                            "columns": ["host", "service", "status"],
                            "message_display": "expanded-md",
                            "sort": {"column": "time", "order": "desc"},
                        },
                        "layout": {"x": 0, "y": 0, "width": 12, "height": 4},
                    },
                ],
            },
        },
    ],
}


def _api(method: str, path: str, body: dict | None = None) -> dict:
    api_key = os.environ["DATADOG_API_KEY"]
    app_key = os.environ["DATADOG_APP_KEY"]
    site = os.getenv("DATADOG_SITE", "datadoghq.com")

    url = f"https://api.{site}{path}"
    data = json.dumps(body).encode("utf-8") if body else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "DD-API-KEY": api_key,
            "DD-APPLICATION-KEY": app_key,
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _delete_existing():
    """Delete any existing dashboard with the same title."""
    result = _api("GET", "/api/v1/dashboard")
    for dash in result.get("dashboards", []):
        if dash["title"] == TITLE:
            print(f"Deleting existing dashboard: {dash['id']}")
            _api("DELETE", f"/api/v1/dashboard/{dash['id']}")


def main():
    api_key = os.getenv("DATADOG_API_KEY", "")
    app_key = os.getenv("DATADOG_APP_KEY", "")

    if not api_key or not app_key or app_key == "REPLACE_ME":
        print("Error: Set DATADOG_API_KEY and DATADOG_APP_KEY in .env first.")
        raise SystemExit(1)

    _delete_existing()

    site = os.getenv("DATADOG_SITE", "datadoghq.com")
    result = _api("POST", "/api/v1/dashboard", DASHBOARD_PAYLOAD)

    print(f"Dashboard created: {result['title']}")
    print(f"URL: https://app.{site}{result['url']}")


if __name__ == "__main__":
    main()
