"""Create a Datadog dashboard for DMS Sentinel.

Requires DATADOG_API_KEY and DATADOG_APP_KEY in the root .env file.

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


DASHBOARD_PAYLOAD = {
    "title": "DMS Sentinel — Pipeline & Agent Observability",
    "description": (
        "Monitors the Aurora PostgreSQL → DMS (CDC) → S3 Parquet pipeline "
        "and the DMS Sentinel AI agent's Bedrock/Claude reasoning traces."
    ),
    "layout_type": "free",
    "widgets": [
        # Header
        {
            "definition": {
                "type": "note",
                "content": (
                    "## DMS Sentinel — Pipeline & Agent Observability\n"
                    "Aurora PostgreSQL → DMS (CDC) → S3 Parquet | Monitored by AI Agent"
                ),
                "background_color": "gray",
                "font_size": "16",
                "text_align": "left",
                "show_tick": False,
            },
            "layout": {"x": 0, "y": 0, "width": 12, "height": 1},
        },
        # DMS Pipeline Health header
        {
            "definition": {
                "type": "note",
                "content": "### DMS Pipeline Health",
                "background_color": "gray",
                "font_size": "16",
                "text_align": "left",
                "show_tick": False,
            },
            "layout": {"x": 0, "y": 1, "width": 12, "height": 1},
        },
        # KPI: CDC Source Latency
        {
            "definition": {
                "type": "query_value",
                "title": "CDC Source Latency (s)",
                "requests": [{"q": "avg:aws.dms.cdclatencysource{*}", "aggregator": "last"}],
                "autoscale": True,
                "precision": 1,
            },
            "layout": {"x": 0, "y": 2, "width": 3, "height": 2},
        },
        # KPI: CDC Target Latency
        {
            "definition": {
                "type": "query_value",
                "title": "CDC Target Latency (s)",
                "requests": [{"q": "avg:aws.dms.cdclatencytarget{*}", "aggregator": "last"}],
                "autoscale": True,
                "precision": 1,
            },
            "layout": {"x": 3, "y": 2, "width": 3, "height": 2},
        },
        # KPI: CDC Throughput
        {
            "definition": {
                "type": "query_value",
                "title": "CDC Throughput (rows/s)",
                "requests": [{"q": "avg:aws.dms.cdcthroughputrowssource{*}", "aggregator": "last"}],
                "autoscale": True,
                "precision": 1,
            },
            "layout": {"x": 6, "y": 2, "width": 3, "height": 2},
        },
        # KPI: CDC Incoming Changes
        {
            "definition": {
                "type": "query_value",
                "title": "CDC Incoming Changes",
                "requests": [{"q": "sum:aws.dms.cdcincomingchanges{*}", "aggregator": "last"}],
                "autoscale": True,
                "precision": 0,
            },
            "layout": {"x": 9, "y": 2, "width": 3, "height": 2},
        },
        # Timeseries: CDC Latency
        {
            "definition": {
                "type": "timeseries",
                "title": "CDC Latency Over Time",
                "requests": [
                    {"q": "avg:aws.dms.cdclatencysource{*}", "display_type": "line"},
                    {"q": "avg:aws.dms.cdclatencytarget{*}", "display_type": "line"},
                ],
                "yaxis": {"include_zero": True},
            },
            "layout": {"x": 0, "y": 4, "width": 6, "height": 3},
        },
        # Timeseries: CDC Throughput
        {
            "definition": {
                "type": "timeseries",
                "title": "CDC Throughput Over Time",
                "requests": [
                    {"q": "avg:aws.dms.cdcthroughputrowssource{*}", "display_type": "line"},
                    {"q": "avg:aws.dms.cdcthroughputrowstarget{*}", "display_type": "line"},
                ],
                "yaxis": {"include_zero": True},
            },
            "layout": {"x": 6, "y": 4, "width": 6, "height": 3},
        },
        # LLM Observability header
        {
            "definition": {
                "type": "note",
                "content": "### Agent LLM Observability (ddtrace)",
                "background_color": "gray",
                "font_size": "16",
                "text_align": "left",
                "show_tick": False,
            },
            "layout": {"x": 0, "y": 7, "width": 12, "height": 1},
        },
        # Timeseries: Bedrock Latency
        {
            "definition": {
                "type": "timeseries",
                "title": "Bedrock Invocation Latency",
                "requests": [
                    {"q": "avg:trace.bedrock.request.duration{service:dms-sentinel}", "display_type": "line"},
                ],
                "yaxis": {"include_zero": True},
            },
            "layout": {"x": 0, "y": 8, "width": 6, "height": 3},
        },
        # Timeseries: Token Usage
        {
            "definition": {
                "type": "timeseries",
                "title": "Bedrock Token Usage",
                "requests": [
                    {
                        "q": "sum:trace.bedrock.request.input_tokens{service:dms-sentinel}.as_count()",
                        "display_type": "bars",
                    },
                    {
                        "q": "sum:trace.bedrock.request.output_tokens{service:dms-sentinel}.as_count()",
                        "display_type": "bars",
                    },
                ],
                "yaxis": {"include_zero": True},
            },
            "layout": {"x": 6, "y": 8, "width": 6, "height": 3},
        },
        # Logs header
        {
            "definition": {
                "type": "note",
                "content": "### DMS & Agent Logs",
                "background_color": "gray",
                "font_size": "16",
                "text_align": "left",
                "show_tick": False,
            },
            "layout": {"x": 0, "y": 11, "width": 12, "height": 1},
        },
        # Log Stream
        {
            "definition": {
                "type": "log_stream",
                "title": "Recent DMS Logs",
                "query": "source:dms OR service:dms-sentinel",
                "columns": ["timestamp", "service", "status", "message"],
                "message_display": "inline",
                "sort": {"column": "time", "order": "desc"},
            },
            "layout": {"x": 0, "y": 12, "width": 12, "height": 4},
        },
    ],
}


def main():
    api_key = os.getenv("DATADOG_API_KEY", "")
    app_key = os.getenv("DATADOG_APP_KEY", "")
    site = os.getenv("DATADOG_SITE", "datadoghq.com")

    if not api_key or not app_key or app_key == "REPLACE_ME":
        print("Error: Set DATADOG_API_KEY and DATADOG_APP_KEY in .env first.")
        raise SystemExit(1)

    endpoint = f"https://api.{site}/api/v1/dashboard"
    data = json.dumps(DASHBOARD_PAYLOAD).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "DD-API-KEY": api_key,
            "DD-APPLICATION-KEY": app_key,
        },
    )

    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read().decode("utf-8"))

    print(f"Dashboard created: {result['title']}")
    print(f"URL: https://app.{site}{result['url']}")


if __name__ == "__main__":
    main()
