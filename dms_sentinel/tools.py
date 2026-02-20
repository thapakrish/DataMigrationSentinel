from __future__ import annotations

import io
import json
import logging
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3
import pyarrow.parquet as pq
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
# Source vs Target comparison
# ---------------------------------------------------------------------------


@tool
def compare_source_target(
    region: str,
    bucket: str,
    rds_endpoint: str,
    rds_port: int,
    db_name: str,
    db_username: str,
    db_password: str,
    tables: list[str] | None = None,
) -> str:
    """Compare row counts between Aurora PostgreSQL source and S3 Parquet target.

    Connects to the source database, counts rows per table, then counts rows
    in the corresponding Parquet files in S3. Returns a per-table comparison
    showing source_rows, target_rows, and whether they match.

    Args:
        region: AWS region.
        bucket: S3 target bucket name.
        rds_endpoint: RDS/Aurora endpoint hostname.
        rds_port: RDS port.
        db_name: Database name.
        db_username: Database username.
        db_password: Database password.
        tables: Optional list of table names. Defaults to users, orders, transactions.
    """
    if tables is None:
        tables = ["users", "orders", "transactions"]

    results: list[dict[str, Any]] = []

    # Source counts via psycopg2
    try:
        import psycopg2

        conn = psycopg2.connect(
            host=rds_endpoint,
            port=rds_port,
            dbname=db_name,
            user=db_username,
            password=db_password,
            connect_timeout=10,
            sslmode="require",
        )
        cur = conn.cursor()
    except Exception as exc:
        return _as_json({"status": "error", "message": f"DB connection failed: {exc}"})

    s3 = _s3_client(region)

    try:
        for table in tables:
            entry: dict[str, Any] = {"table": table}

            # Source row count
            try:
                cur.execute(f"SELECT COUNT(*) FROM public.{table}")  # noqa: S608
                entry["source_rows"] = cur.fetchone()[0]
            except Exception as exc:
                entry["source_rows"] = None
                entry["source_error"] = str(exc)
                conn.rollback()

            # Target: count rows across all Parquet files under public/{table}/
            prefix = f"public/{table}/"
            target_rows = 0
            file_count = 0
            try:
                paginator = s3.get_paginator("list_objects_v2")
                for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
                    for obj in page.get("Contents", []):
                        if obj["Key"].endswith(".parquet"):
                            resp = s3.get_object(Bucket=bucket, Key=obj["Key"])
                            buf = io.BytesIO(resp["Body"].read())
                            table_data = pq.read_table(buf)
                            target_rows += table_data.num_rows
                            file_count += 1
                entry["target_rows"] = target_rows
                entry["target_files"] = file_count
            except Exception as exc:
                entry["target_rows"] = None
                entry["target_error"] = str(exc)

            # Match status
            if entry.get("source_rows") is not None and entry.get("target_rows") is not None:
                entry["match"] = entry["source_rows"] == entry["target_rows"]
            else:
                entry["match"] = None

            results.append(entry)
    finally:
        cur.close()
        conn.close()

    return _as_json({"status": "ok", "comparisons": results})


# ---------------------------------------------------------------------------
# Replication instance health
# ---------------------------------------------------------------------------


@tool
def check_replication_instance(
    region: str,
    replication_instance_arn: str,
) -> str:
    """Check DMS replication instance health — status, class, storage, and recent events.

    Args:
        region: AWS region.
        replication_instance_arn: ARN of the DMS replication instance.
    """
    try:
        client = _dms_client(region)
        resp = client.describe_replication_instances(
            Filters=[{"Name": "replication-instance-arn", "Values": [replication_instance_arn]}]
        )
        instances = resp.get("ReplicationInstances", [])
        if not instances:
            return _as_json({"status": "error", "message": f"No instance found for ARN: {replication_instance_arn}"})

        inst = instances[0]
        info = {
            "instance_id": inst.get("ReplicationInstanceIdentifier"),
            "status": inst.get("ReplicationInstanceStatus"),
            "instance_class": inst.get("ReplicationInstanceClass"),
            "allocated_storage_gb": inst.get("AllocatedStorage"),
            "free_storage_mb": inst.get("FreeUntilAllocatedStorage"),
            "engine_version": inst.get("EngineVersion"),
            "multi_az": inst.get("MultiAZ"),
            "publicly_accessible": inst.get("PubliclyAccessible"),
            "vpc_id": inst.get("ReplicationSubnetGroup", {}).get("VpcId"),
        }

        # Recent events (last 30 minutes)
        now = datetime.now(UTC)
        events_resp = client.describe_events(
            SourceIdentifier=inst.get("ReplicationInstanceIdentifier"),
            SourceType="replication-instance",
            StartTime=now - timedelta(minutes=30),
            EndTime=now,
        )
        events = [
            {"date": str(e.get("Date")), "message": e.get("Message")}
            for e in events_resp.get("Events", [])
        ]

        return _as_json({"status": "ok", "instance": info, "recent_events": events})
    except (ClientError, BotoCoreError) as exc:
        return _as_json({"status": "error", "message": str(exc)})


# ---------------------------------------------------------------------------
# Parquet file reader
# ---------------------------------------------------------------------------


@tool
def read_parquet_file(
    region: str,
    bucket: str,
    key: str,
    max_rows: int = 10,
) -> str:
    """Read a single Parquet file from S3 and return its schema and sample rows.

    Args:
        region: AWS region.
        bucket: S3 bucket name.
        key: S3 object key for the Parquet file.
        max_rows: Maximum number of rows to return (default 10).
    """
    try:
        s3 = _s3_client(region)
        resp = s3.get_object(Bucket=bucket, Key=key)
        buf = io.BytesIO(resp["Body"].read())
        table = pq.read_table(buf)

        schema_info = [
            {"name": field.name, "type": str(field.type)}
            for field in table.schema
        ]

        sample = table.slice(0, min(max_rows, table.num_rows)).to_pydict()
        rows = []
        if sample:
            num_sample_rows = len(next(iter(sample.values())))
            for i in range(num_sample_rows):
                rows.append({col: vals[i] for col, vals in sample.items()})

        return _as_json({
            "status": "ok",
            "key": key,
            "total_rows": table.num_rows,
            "schema": schema_info,
            "sample_rows": rows,
        })
    except (ClientError, BotoCoreError) as exc:
        return _as_json({"status": "error", "message": str(exc)})
    except Exception as exc:
        return _as_json({"status": "error", "message": f"Failed to read Parquet: {exc}"})


# ---------------------------------------------------------------------------
# Datadog monitor management
# ---------------------------------------------------------------------------


@tool
def manage_datadog_monitor(
    datadog_site: str,
    datadog_api_key: str,
    datadog_app_key: str,
    action: str,
    monitor_type: str = "",
    query: str = "",
    name: str = "",
    message: str = "",
    critical_threshold: float | None = None,
    warning_threshold: float | None = None,
    monitor_id: int | None = None,
) -> str:
    """Create or update a Datadog monitor.

    Args:
        datadog_site: Datadog site (e.g. datadoghq.com).
        datadog_api_key: Datadog API key.
        datadog_app_key: Datadog Application key.
        action: 'create' or 'update'.
        monitor_type: Monitor type (e.g. 'metric alert', 'query alert'). Required for create.
        query: Monitor query string. Required for create.
        name: Monitor name. Required for create.
        message: Notification message.
        critical_threshold: Critical alert threshold.
        warning_threshold: Warning alert threshold.
        monitor_id: Monitor ID. Required for update.
    """
    if not datadog_api_key or not datadog_app_key:
        return _as_json({"status": "skipped", "reason": "Missing DATADOG_API_KEY or DATADOG_APP_KEY"})

    if action not in ("create", "update"):
        return _as_json({"status": "error", "message": f"Invalid action '{action}'. Use 'create' or 'update'."})

    try:
        from datadog_api_client import ApiClient, Configuration
        from datadog_api_client.v1.api.monitors_api import MonitorsApi
        from datadog_api_client.v1.model.monitor import Monitor
        from datadog_api_client.v1.model.monitor_options import MonitorOptions
        from datadog_api_client.v1.model.monitor_thresholds import MonitorThresholds
        from datadog_api_client.v1.model.monitor_type import MonitorType

        config = Configuration()
        config.api_key["apiKeyAuth"] = datadog_api_key
        config.api_key["appKeyAuth"] = datadog_app_key
        config.server_variables["site"] = datadog_site

        thresholds_kwargs: dict[str, Any] = {}
        if critical_threshold is not None:
            thresholds_kwargs["critical"] = critical_threshold
        if warning_threshold is not None:
            thresholds_kwargs["warning"] = warning_threshold

        with ApiClient(config) as api_client:
            api = MonitorsApi(api_client)

            if action == "create":
                if not monitor_type or not query or not name:
                    return _as_json({"status": "error", "message": "create requires monitor_type, query, and name"})

                body = Monitor(
                    type=MonitorType(monitor_type),
                    query=query,
                    name=name,
                    message=message or "",
                    options=MonitorOptions(
                        thresholds=MonitorThresholds(**thresholds_kwargs) if thresholds_kwargs else None,
                    ),
                )
                resp = api.create_monitor(body=body)
                return _as_json({
                    "status": "ok",
                    "action": "created",
                    "monitor_id": resp.id,
                    "name": resp.name,
                })

            else:  # update
                if monitor_id is None:
                    return _as_json({"status": "error", "message": "update requires monitor_id"})

                update_kwargs: dict[str, Any] = {}
                if query:
                    update_kwargs["query"] = query
                if name:
                    update_kwargs["name"] = name
                if message:
                    update_kwargs["message"] = message
                if monitor_type:
                    update_kwargs["type"] = MonitorType(monitor_type)
                if thresholds_kwargs:
                    update_kwargs["options"] = MonitorOptions(
                        thresholds=MonitorThresholds(**thresholds_kwargs),
                    )

                body = Monitor(**update_kwargs)
                resp = api.update_monitor(monitor_id=monitor_id, body=body)
                return _as_json({
                    "status": "ok",
                    "action": "updated",
                    "monitor_id": resp.id,
                    "name": resp.name,
                })

    except Exception as exc:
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
