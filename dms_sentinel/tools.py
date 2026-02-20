from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from strands import tool

logger = logging.getLogger(__name__)

_SAFE_START_TYPES = {"resume-processing"}
_TASK_WAIT_POLL_SECONDS = 5
_TASK_WAIT_TIMEOUT_SECONDS = 120


def _dms_client(region: str):
    return boto3.client("dms", region_name=region)


def _as_json(value: Any) -> str:
    return json.dumps(value, default=str, indent=2, sort_keys=True)


def _get_task(region: str, replication_task_arn: str) -> dict[str, Any]:
    client = _dms_client(region)
    response = client.describe_replication_tasks(
        Filters=[{"Name": "replication-task-arn", "Values": [replication_task_arn]}]
    )
    tasks = response.get("ReplicationTasks", [])
    if not tasks:
        raise ValueError(f"No DMS task found for ARN: {replication_task_arn}")
    return tasks[0]


def _wait_for_task_status(
    region: str,
    replication_task_arn: str,
    target_statuses: set[str],
    timeout_seconds: int = _TASK_WAIT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Poll DMS task until it reaches one of the target statuses."""
    deadline = time.monotonic() + timeout_seconds
    while True:
        task = _get_task(region=region, replication_task_arn=replication_task_arn)
        status = task.get("Status", "")
        if status in target_statuses:
            return task
        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"DMS task did not reach {target_statuses} within {timeout_seconds}s "
                f"(current: {status})"
            )
        time.sleep(_TASK_WAIT_POLL_SECONDS)


def _stop_task_if_running(region: str, replication_task_arn: str) -> str:
    """Stop the DMS task and wait until it reaches 'stopped' state. Returns final status."""
    _ALREADY_STOPPED = {"stopped", "created", "failed", "ready"}
    _NEEDS_STOP = {"running", "starting"}

    task = _get_task(region=region, replication_task_arn=replication_task_arn)
    current_status = task.get("Status", "")
    if current_status in _ALREADY_STOPPED:
        return current_status
    if current_status in _NEEDS_STOP:
        client = _dms_client(region)
        client.stop_replication_task(ReplicationTaskArn=replication_task_arn)
    stopped_task = _wait_for_task_status(
        region=region,
        replication_task_arn=replication_task_arn,
        target_statuses=_ALREADY_STOPPED,
    )
    return stopped_task.get("Status", "")


# ---------------------------------------------------------------------------
# Datadog: Logs
# ---------------------------------------------------------------------------

def _query_logs_sdk(
    datadog_site: str,
    datadog_api_key: str,
    datadog_app_key: str,
    logs_query: str,
    window_minutes: int,
    limit: int,
) -> dict[str, Any]:
    """Primary: query Datadog logs via the official SDK."""
    from datadog_api_client import Configuration, ApiClient
    from datadog_api_client.v2.api.logs_api import LogsApi
    from datadog_api_client.v2.model.logs_list_request import LogsListRequest
    from datadog_api_client.v2.model.logs_list_request_page import LogsListRequestPage
    from datadog_api_client.v2.model.logs_query_filter import LogsQueryFilter
    from datadog_api_client.v2.model.logs_sort import LogsSort

    now = datetime.now(UTC)
    start = now - timedelta(minutes=window_minutes)

    config = Configuration()
    config.api_key["apiKeyAuth"] = datadog_api_key
    config.api_key["appKeyAuth"] = datadog_app_key
    config.server_variables["site"] = datadog_site

    body = LogsListRequest(
        filter=LogsQueryFilter(
            query=logs_query,
            _from=start.isoformat(),
            to=now.isoformat(),
        ),
        sort=LogsSort.TIMESTAMP_ASCENDING,
        page=LogsListRequestPage(limit=limit),
    )

    with ApiClient(config) as api_client:
        api = LogsApi(api_client)
        response = api.list_logs(body=body)

    logs = []
    for item in response.data or []:
        attrs = item.attributes
        logs.append(
            {
                "timestamp": str(attrs.timestamp) if attrs.timestamp else None,
                "service": attrs.service,
                "status": attrs.status,
                "message": attrs.message,
            }
        )
    return {
        "status": "ok",
        "source": "sdk",
        "query": logs_query,
        "window_minutes": window_minutes,
        "count": len(logs),
        "logs": logs,
    }


def _query_logs_rest(
    datadog_site: str,
    datadog_api_key: str,
    datadog_app_key: str,
    logs_query: str,
    window_minutes: int,
    limit: int,
) -> dict[str, Any]:
    """Fallback: query Datadog logs via raw REST/urllib."""
    now = datetime.now(UTC)
    start = now - timedelta(minutes=window_minutes)
    payload = {
        "filter": {
            "query": logs_query,
            "from": start.isoformat(),
            "to": now.isoformat(),
        },
        "sort": "timestamp",
        "page": {"limit": limit},
    }
    endpoint = f"https://api.{datadog_site}/api/v2/logs/events/search"
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "DD-API-KEY": datadog_api_key,
            "DD-APPLICATION-KEY": datadog_app_key,
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        parsed = json.loads(resp.read().decode("utf-8"))

    logs = []
    for item in parsed.get("data", []):
        attrs = item.get("attributes", {})
        logs.append(
            {
                "timestamp": attrs.get("timestamp"),
                "service": attrs.get("service"),
                "status": attrs.get("status"),
                "message": attrs.get("message"),
            }
        )
    return {
        "status": "ok",
        "source": "rest_fallback",
        "query": logs_query,
        "window_minutes": window_minutes,
        "count": len(logs),
        "logs": logs,
    }


@tool
def query_datadog_logs(
    datadog_site: str,
    datadog_api_key: str,
    datadog_app_key: str,
    logs_query: str,
    window_minutes: int = 10,
    limit: int = 50,
) -> str:
    """Fetch recent Datadog logs for DMS anomaly detection. Uses SDK with REST fallback."""
    if not datadog_api_key or not datadog_app_key:
        return _as_json(
            {"status": "skipped", "reason": "Missing DATADOG_API_KEY or DATADOG_APP_KEY"}
        )

    try:
        result = _query_logs_sdk(
            datadog_site=datadog_site,
            datadog_api_key=datadog_api_key,
            datadog_app_key=datadog_app_key,
            logs_query=logs_query,
            window_minutes=window_minutes,
            limit=limit,
        )
        return _as_json(result)
    except Exception as sdk_err:
        logger.warning("Datadog SDK logs query failed, falling back to REST: %s", sdk_err)

    try:
        result = _query_logs_rest(
            datadog_site=datadog_site,
            datadog_api_key=datadog_api_key,
            datadog_app_key=datadog_app_key,
            logs_query=logs_query,
            window_minutes=window_minutes,
            limit=limit,
        )
        return _as_json(result)
    except Exception as rest_err:
        return _as_json({"status": "error", "message": f"Both SDK and REST failed: {rest_err}"})


# ---------------------------------------------------------------------------
# Datadog: Metrics
# ---------------------------------------------------------------------------

@tool
def query_datadog_metrics(
    datadog_site: str,
    datadog_api_key: str,
    datadog_app_key: str,
    metric_queries: list[str],
    window_minutes: int = 15,
) -> str:
    """Fetch Datadog metrics (e.g. DMS replication lag, CDC throughput) for anomaly detection."""
    if not datadog_api_key or not datadog_app_key:
        return _as_json(
            {"status": "skipped", "reason": "Missing DATADOG_API_KEY or DATADOG_APP_KEY"}
        )

    try:
        from datadog_api_client import Configuration, ApiClient
        from datadog_api_client.v1.api.metrics_api import MetricsApi

        now = datetime.now(UTC)
        start = now - timedelta(minutes=window_minutes)

        config = Configuration()
        config.api_key["apiKeyAuth"] = datadog_api_key
        config.api_key["appKeyAuth"] = datadog_app_key
        config.server_variables["site"] = datadog_site

        results = {}
        with ApiClient(config) as api_client:
            api = MetricsApi(api_client)
            for query_str in metric_queries:
                response = api.query_metrics(
                    _from=int(start.timestamp()),
                    to=int(now.timestamp()),
                    query=query_str,
                )
                series_list = []
                for series in response.series or []:
                    points = []
                    for point in series.pointlist or []:
                        points.append({"timestamp": point[0], "value": point[1]})
                    series_list.append(
                        {
                            "metric": series.metric,
                            "scope": series.scope,
                            "points": points,
                        }
                    )
                results[query_str] = series_list

        return _as_json(
            {
                "status": "ok",
                "window_minutes": window_minutes,
                "metrics": results,
            }
        )
    except Exception as exc:
        return _as_json({"status": "error", "message": str(exc)})


# ---------------------------------------------------------------------------
# DMS tools
# ---------------------------------------------------------------------------

@tool
def get_dms_status(region: str, replication_task_arn: str) -> str:
    """Get DMS replication task and table statistics."""
    try:
        task = _get_task(region=region, replication_task_arn=replication_task_arn)
        client = _dms_client(region)
        table_stats = client.describe_table_statistics(ReplicationTaskArn=replication_task_arn)
        payload = {
            "status": "ok",
            "task": {
                "replication_task_arn": task.get("ReplicationTaskArn"),
                "replication_task_id": task.get("ReplicationTaskIdentifier"),
                "replication_task_stats": task.get("ReplicationTaskStats", {}),
                "status": task.get("Status"),
                "stop_reason": task.get("StopReason"),
                "last_failure_message": task.get("LastFailureMessage"),
                "table_mappings": task.get("TableMappings"),
                "replication_task_settings": task.get("ReplicationTaskSettings"),
            },
            "table_statistics": table_stats.get("TableStatistics", []),
        }
        return _as_json(payload)
    except (ClientError, BotoCoreError, ValueError) as exc:
        return _as_json({"status": "error", "message": str(exc)})


@tool
def modify_dms_mapping(
    region: str,
    replication_task_arn: str,
    table_mappings_json: str,
) -> str:
    """Stop the DMS task (if running), modify table mappings, then leave it stopped for restart."""
    try:
        _ = json.loads(table_mappings_json)
    except json.JSONDecodeError as exc:
        return _as_json({"status": "error", "message": f"Invalid JSON: {exc}"})

    try:
        _stop_task_if_running(region=region, replication_task_arn=replication_task_arn)
        task = _get_task(region=region, replication_task_arn=replication_task_arn)
        client = _dms_client(region)
        response = client.modify_replication_task(
            ReplicationTaskArn=replication_task_arn,
            ReplicationTaskIdentifier=task["ReplicationTaskIdentifier"],
            MigrationType=task["MigrationType"],
            TableMappings=table_mappings_json,
        )
        _wait_for_task_status(
            region=region,
            replication_task_arn=replication_task_arn,
            target_statuses={"stopped", "ready"},
        )
        updated = response.get("ReplicationTask", {})
        return _as_json(
            {
                "status": "ok",
                "message": "DMS table mappings updated",
                "replication_task_arn": updated.get("ReplicationTaskArn"),
                "status_after_modify": updated.get("Status"),
            }
        )
    except (ClientError, BotoCoreError, ValueError, TimeoutError) as exc:
        return _as_json({"status": "error", "message": str(exc)})


@tool
def restart_dms_task(
    region: str,
    replication_task_arn: str,
    start_replication_task_type: str = "resume-processing",
) -> str:
    """Stop (if running) and restart a DMS replication task.

    Only 'resume-processing' is accepted as input. However, if the task is in
    'created' state (never started), resume-processing is invalid in the DMS API,
    so the code automatically falls back to 'start-replication'. This is safe
    because a created task has no CDC checkpoint to lose.
    """
    if start_replication_task_type not in _SAFE_START_TYPES:
        return _as_json(
            {
                "status": "error",
                "message": f"Unsafe start type '{start_replication_task_type}'. "
                f"Allowed: {_SAFE_START_TYPES}",
            }
        )

    client = _dms_client(region)
    try:
        pre_stop_status = _stop_task_if_running(region=region, replication_task_arn=replication_task_arn)

        effective_start_type = start_replication_task_type
        if pre_stop_status == "created":
            effective_start_type = "start-replication"

        response = client.start_replication_task(
            ReplicationTaskArn=replication_task_arn,
            StartReplicationTaskType=effective_start_type,
        )
        started = response.get("ReplicationTask", {})
        message = "DMS replication task restarted"
        if effective_start_type != start_replication_task_type:
            message += (
                f" (used '{effective_start_type}' instead of "
                f"'{start_replication_task_type}' because task was in '{pre_stop_status}' state)"
            )
        return _as_json(
            {
                "status": "ok",
                "message": message,
                "replication_task_arn": started.get("ReplicationTaskArn"),
                "effective_start_type": effective_start_type,
                "status_after_start": started.get("Status"),
            }
        )
    except (ClientError, BotoCoreError, ValueError, TimeoutError) as exc:
        return _as_json({"status": "error", "message": str(exc)})


# ---------------------------------------------------------------------------
# S3 target inspection
# ---------------------------------------------------------------------------


def _s3_client(region: str):
    return boto3.client("s3", region_name=region)


@tool
def check_s3_target(
    region: str,
    bucket: str,
    prefix: str = "",
    max_keys: int = 20,
) -> str:
    """Check the S3 target bucket for CDC Parquet output files.

    Returns recent objects (sorted newest-first), total object count under the
    prefix, and the timestamp of the most recent write. Use this to verify that
    DMS is actually delivering data to S3.

    Args:
        region: AWS region.
        bucket: S3 bucket name.
        prefix: Optional key prefix to filter (e.g. a schema/table path).
        max_keys: Max number of recent objects to return (default 20).
    """
    try:
        client = _s3_client(region)

        # Get recent objects (newest first)
        paginator = client.get_paginator("list_objects_v2")
        all_objects: list[dict] = []
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                all_objects.append({
                    "key": obj["Key"],
                    "size_bytes": obj["Size"],
                    "last_modified": obj["LastModified"],
                })

        all_objects.sort(key=lambda o: o["last_modified"], reverse=True)

        total_count = len(all_objects)
        total_size = sum(o["size_bytes"] for o in all_objects)
        latest = all_objects[0] if all_objects else None

        recent = all_objects[:max_keys]

        return _as_json({
            "status": "ok",
            "bucket": bucket,
            "prefix": prefix or "(root)",
            "total_objects": total_count,
            "total_size_bytes": total_size,
            "latest_object": {
                "key": latest["key"],
                "size_bytes": latest["size_bytes"],
                "last_modified": latest["last_modified"],
            } if latest else None,
            "recent_objects": recent,
        })
    except (ClientError, BotoCoreError) as exc:
        return _as_json({"status": "error", "message": str(exc)})


# ---------------------------------------------------------------------------
# Raw helpers for orchestration loop (return dicts, not JSON strings)
# ---------------------------------------------------------------------------

def get_dms_status_raw(region: str, replication_task_arn: str) -> dict[str, Any]:
    return json.loads(get_dms_status(region=region, replication_task_arn=replication_task_arn))


def query_datadog_logs_raw(
    datadog_site: str,
    datadog_api_key: str,
    datadog_app_key: str,
    logs_query: str,
    window_minutes: int,
    limit: int,
) -> dict[str, Any]:
    return json.loads(
        query_datadog_logs(
            datadog_site=datadog_site,
            datadog_api_key=datadog_api_key,
            datadog_app_key=datadog_app_key,
            logs_query=logs_query,
            window_minutes=window_minutes,
            limit=limit,
        )
    )


def query_datadog_metrics_raw(
    datadog_site: str,
    datadog_api_key: str,
    datadog_app_key: str,
    metric_queries: list[str],
    window_minutes: int,
) -> dict[str, Any]:
    return json.loads(
        query_datadog_metrics(
            datadog_site=datadog_site,
            datadog_api_key=datadog_api_key,
            datadog_app_key=datadog_app_key,
            metric_queries=metric_queries,
            window_minutes=window_minutes,
        )
    )
