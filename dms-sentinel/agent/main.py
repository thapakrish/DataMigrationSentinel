"""DMS Sentinel AG-UI Backend.

Serves the DMS Sentinel agent via AG-UI protocol for CopilotKit integration.
Wraps our existing tools with config-aware wrappers so the LLM doesn't need
to pass credentials or ARNs. Datadog observability is provided via the
Datadog MCP server (search logs, query metrics, list monitors, etc.).
"""

import json
import logging
import os
from pathlib import Path

from ag_ui_strands import (
    StrandsAgent,
    StrandsAgentConfig,
    ToolBehavior,
    create_strands_app,
)
from dotenv import load_dotenv
from mcp import StdioServerParameters
from mcp.client.stdio import stdio_client
from strands import Agent, tool
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient

# Load .env from project root (two levels up: agent/ -> dms-sentinel/ -> project root)
_project_root = Path(__file__).resolve().parent.parent.parent
load_dotenv(_project_root / ".env")

from dms_sentinel.config import Settings
from dms_sentinel.tools import (
    check_replication_instance,
    check_s3_target,
    compare_source_target,
    get_dms_status,
    manage_datadog_monitor,
    modify_dms_mapping,
    read_parquet_file,
    restart_dms_task,
)

logger = logging.getLogger(__name__)

# Load settings from environment — validates required vars like DMS_REPLICATION_TASK_ARN
settings = Settings.from_env()

# Remediation attempt counter — enforces max-3-attempts guardrail at the tool level
_remediation_attempts = 0
_MAX_REMEDIATION_ATTEMPTS = settings.max_remediation_attempts

# Accumulated UI state (module-level, single-user hackathon demo)
_recent_actions: list[dict] = []
_last_diagnosis: dict | None = None

# ---------------------------------------------------------------------------
# Datadog MCP — provides logs, metrics, monitors, incidents via MCP protocol
# ---------------------------------------------------------------------------

datadog_mcp = MCPClient(
    lambda: stdio_client(
        StdioServerParameters(
            command="npx",
            args=["-y", "@winor30/mcp-server-datadog"],
            env={
                "DATADOG_API_KEY": settings.datadog_api_key,
                "DATADOG_APP_KEY": settings.datadog_app_key,
                "DATADOG_SITE": settings.datadog_site,
                "PATH": os.environ.get("PATH", ""),
            },
        )
    )
)


def _check_remediation_budget() -> str | None:
    """Return an error JSON string if the budget is exhausted, else None."""
    if _remediation_attempts >= _MAX_REMEDIATION_ATTEMPTS:
        return json.dumps({
            "status": "blocked",
            "message": (
                f"Remediation budget exhausted ({_remediation_attempts}/{_MAX_REMEDIATION_ATTEMPTS} attempts). "
                "Escalate to a human operator."
            ),
        })
    return None


# ---------------------------------------------------------------------------
# AG-UI wrapper tools — close over `settings` so the LLM calls them with
# zero or minimal arguments.
# ---------------------------------------------------------------------------


@tool
def get_pipeline_status() -> str:
    """Get the current DMS replication pipeline status including task state,
    replication statistics, and table statistics. Use this first to check
    whether the pipeline is healthy or has issues."""
    return get_dms_status(
        region=settings.aws_region,
        replication_task_arn=settings.dms_replication_task_arn,
    )


@tool
def update_table_mappings(table_mappings_json: str) -> str:
    """Update DMS table-mapping configuration. Stops the task, applies the new
    mappings, then leaves it stopped so it can be restarted cleanly.

    Args:
        table_mappings_json: Valid DMS table-mappings JSON string.
    """
    global _remediation_attempts
    blocked = _check_remediation_budget()
    if blocked:
        return blocked

    _remediation_attempts += 1
    result = modify_dms_mapping(
        region=settings.aws_region,
        replication_task_arn=settings.dms_replication_task_arn,
        table_mappings_json=table_mappings_json,
    )
    parsed = json.loads(result)
    if parsed.get("status") == "ok":
        _remediation_attempts = 0
    return result


@tool
def restart_pipeline() -> str:
    """Restart the DMS replication task using resume-processing mode.
    This is safe and preserves the CDC checkpoint."""
    global _remediation_attempts
    blocked = _check_remediation_budget()
    if blocked:
        return blocked

    _remediation_attempts += 1
    result = restart_dms_task(
        region=settings.aws_region,
        replication_task_arn=settings.dms_replication_task_arn,
        start_replication_task_type="resume-processing",
    )
    parsed = json.loads(result)
    if parsed.get("status") == "ok":
        _remediation_attempts = 0
    return result


@tool
def check_s3_output(prefix: str = "") -> str:
    """Check the S3 target bucket for CDC Parquet files. Shows recent objects,
    total count, and last write timestamp. Use this to verify DMS is delivering
    data to S3.

    Args:
        prefix: Optional key prefix to filter (e.g. a schema/table path).
    """
    return check_s3_target(
        region=settings.aws_region,
        bucket=settings.s3_target_bucket,
        prefix=prefix,
    )


@tool
def compare_pipeline_data() -> str:
    """Compare row counts between the Aurora PostgreSQL source database and S3
    Parquet target for all replicated tables. Use this to verify data
    completeness and detect row count mismatches."""
    return compare_source_target(
        region=settings.aws_region,
        bucket=settings.s3_target_bucket,
        rds_endpoint=settings.rds_endpoint,
        rds_port=settings.rds_port,
        db_name=settings.db_name,
        db_username=settings.db_username,
        db_password=settings.db_password,
    )


@tool
def check_instance_health() -> str:
    """Check the DMS replication instance health — status, instance class,
    storage, engine version, and recent events from the last 30 minutes."""
    return check_replication_instance(
        region=settings.aws_region,
        replication_instance_arn=settings.dms_replication_instance_arn,
    )


@tool
def preview_parquet(key: str, max_rows: int = 10) -> str:
    """Read a Parquet file from the S3 target bucket and return its schema
    and sample rows. Use check_s3_output first to find available file keys.

    Args:
        key: S3 object key for the Parquet file.
        max_rows: Maximum number of sample rows to return (default 10).
    """
    return read_parquet_file(
        region=settings.aws_region,
        bucket=settings.s3_target_bucket,
        key=key,
        max_rows=max_rows,
    )


@tool
def manage_monitor(
    action: str,
    monitor_type: str = "",
    query: str = "",
    name: str = "",
    message: str = "",
    critical_threshold: float | None = None,
    warning_threshold: float | None = None,
    monitor_id: int | None = None,
) -> str:
    """Create or update a Datadog monitor for DMS pipeline alerting.

    Args:
        action: 'create' or 'update'.
        monitor_type: Monitor type (e.g. 'metric alert'). Required for create.
        query: Monitor query string. Required for create.
        name: Monitor name. Required for create.
        message: Notification message.
        critical_threshold: Critical alert threshold.
        warning_threshold: Warning alert threshold.
        monitor_id: Existing monitor ID. Required for update.
    """
    return manage_datadog_monitor(
        datadog_site=settings.datadog_site,
        datadog_api_key=settings.datadog_api_key,
        datadog_app_key=settings.datadog_app_key,
        action=action,
        monitor_type=monitor_type,
        query=query,
        name=name,
        message=message,
        critical_threshold=critical_threshold,
        warning_threshold=warning_threshold,
        monitor_id=monitor_id,
    )


# ---------------------------------------------------------------------------
# State context builder — injects dashboard state into the LLM prompt
# ---------------------------------------------------------------------------


def build_sentinel_prompt(input_data, user_message: str) -> str:
    """Inject current pipeline context from the UI state into the prompt."""
    state_dict = getattr(input_data, "state", None)
    context_parts: list[str] = []

    if isinstance(state_dict, dict):
        status = state_dict.get("pipelineStatus", "unknown")
        context_parts.append(f"Current pipeline status: {status}")

        diagnosis = state_dict.get("lastDiagnosis")
        if diagnosis:
            context_parts.append(
                f"Last diagnosis: {diagnosis.get('summary', 'N/A')} "
                f"(severity: {diagnosis.get('severity', 'unknown')}, "
                f"confidence: {diagnosis.get('confidence', 0):.0%})"
            )

    if context_parts:
        context = "\n".join(context_parts)
        return f"Pipeline context:\n{context}\n\nUser request: {user_message}"

    return user_message


# ---------------------------------------------------------------------------
# State extractors — emit state snapshots to the UI after tool calls
# ---------------------------------------------------------------------------


def pipeline_state_from_result(context):
    """Extract pipeline status and a basic diagnosis from get_pipeline_status."""
    global _last_diagnosis
    try:
        result = context.result_data
        if isinstance(result, str):
            result = json.loads(result)

        if result.get("status") != "ok":
            _last_diagnosis = {
                "rootCause": result.get("message", "Tool call failed"),
                "severity": "high",
                "confidence": 1.0,
                "summary": "Failed to retrieve pipeline status.",
                "action": "none",
            }
            return {
                "pipelineStatus": "failed",
                "lastDiagnosis": _last_diagnosis,
                "recentActions": _recent_actions,
            }

        task = result.get("task", {})
        task_status = task.get("status", "unknown")
        failure_msg = task.get("last_failure_message") or ""
        stop_reason = task.get("stop_reason") or ""

        if task_status in ("running", "starting"):
            pipeline_status = "healthy"
            _last_diagnosis = {
                "rootCause": "No issues detected",
                "severity": "low",
                "confidence": 0.9,
                "summary": "Pipeline is replicating normally.",
                "action": "none",
            }
        elif task_status in ("stopped", "stopping", "failed", "error"):
            pipeline_status = "failed"
            root_cause = failure_msg or stop_reason or f"Task is {task_status}"
            _last_diagnosis = {
                "rootCause": root_cause,
                "severity": "high",
                "confidence": 0.8,
                "summary": f"Pipeline {task_status}: {root_cause}",
                "action": "restart_task" if not failure_msg else "none",
            }
        else:
            pipeline_status = "degraded"
            _last_diagnosis = {
                "rootCause": f"Task in unexpected state: {task_status}",
                "severity": "medium",
                "confidence": 0.6,
                "summary": f"Pipeline in '{task_status}' state — may need attention.",
                "action": "none",
            }

        return {
            "pipelineStatus": pipeline_status,
            "lastDiagnosis": _last_diagnosis,
            "recentActions": _recent_actions,
        }
    except Exception:
        logger.exception("Failed to extract pipeline state from tool result")
        return None


def remediation_state_from_result(context):
    """Extract remediation action result into UI state, accumulating history."""
    try:
        result = context.result_data
        if isinstance(result, str):
            result = json.loads(result)

        action = {
            "type": context.tool_name,
            "status": result.get("status", "unknown"),
            "timestamp": "",
            "message": result.get("message", ""),
        }
        _recent_actions.append(action)

        return {
            "recentActions": list(_recent_actions),
            **({"lastDiagnosis": _last_diagnosis} if _last_diagnosis else {}),
        }
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Agent wiring
# ---------------------------------------------------------------------------

config = StrandsAgentConfig(
    state_context_builder=build_sentinel_prompt,
    tool_behaviors={
        "get_pipeline_status": ToolBehavior(
            state_from_result=pipeline_state_from_result,
        ),
        "restart_pipeline": ToolBehavior(
            state_from_result=remediation_state_from_result,
        ),
        "update_table_mappings": ToolBehavior(
            state_from_result=remediation_state_from_result,
        ),
    },
)

model = BedrockModel(
    model_id=settings.bedrock_model_id,
    region_name=settings.aws_region,
)

SYSTEM_PROMPT = """\
You are DMS Sentinel, an AI reliability engineer specialising in AWS DMS CDC
pipelines that replicate from Aurora PostgreSQL to S3 (Parquet).

Your tools:

DMS Pipeline Tools (native):
- get_pipeline_status — check DMS task state, stats, table statistics
- update_table_mappings — modify DMS table mappings (stops task first)
- restart_pipeline — safely restart the DMS replication task
- check_s3_output — list recent Parquet files in the S3 target bucket, verify
  data delivery, check file counts and last write timestamp
- compare_pipeline_data — compare row counts between Aurora source DB and S3
  Parquet target for all replicated tables; detect data completeness issues
- check_instance_health — check DMS replication instance health: status,
  instance class, storage, engine version, and recent events
- preview_parquet — read a Parquet file from S3 and show its schema and sample
  rows; use check_s3_output first to find available file keys
- manage_monitor — create or update a Datadog monitor (e.g. alert on
  replication lag exceeding a threshold)

Datadog Observability Tools (via MCP):
- get_logs — search Datadog logs for DMS errors and anomalies
- query_metrics — query DMS replication lag, CDC throughput, error rates
- get_monitors — check Datadog monitor statuses and alerts
- list_incidents — check for active incidents

Guidelines:
- Always check pipeline status before recommending actions.
- When investigating delivery issues, check both DMS status and S3 output to
  confirm data is actually landing in the target bucket.
- Use compare_pipeline_data to verify source-target consistency when users ask
  about data completeness or row count mismatches.
- Use Datadog MCP tools (get_logs, query_metrics, get_monitors) to gather
  observability data for diagnosis. Correlate DMS status with Datadog signals.
- When creating Datadog monitors, explain the query and thresholds before
  calling manage_monitor so the user can confirm.
- Prefer no action over risky changes when confidence is low.
- Never perform destructive actions on the source database.
- You have a hard limit of 3 remediation attempts (restart or mapping update).
  After 3 failed attempts the tools will refuse further actions — escalate to
  a human operator instead.
- Explain your reasoning clearly and concisely.
"""

strands_agent = Agent(
    model=model,
    system_prompt=SYSTEM_PROMPT,
    tools=[
        datadog_mcp,
        get_pipeline_status,
        update_table_mappings,
        restart_pipeline,
        check_s3_output,
        compare_pipeline_data,
        check_instance_health,
        preview_parquet,
        manage_monitor,
    ],
)

agui_agent = StrandsAgent(
    agent=strands_agent,
    name="strands_agent",
    description="DMS Sentinel — AI reliability engineer for AWS DMS CDC pipelines",
    config=config,
)

agent_path = os.getenv("AGENT_PATH", "/")
app = create_strands_app(agui_agent, agent_path)

if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("AGENT_PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
