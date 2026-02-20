from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field
from strands import Agent
from strands.models import BedrockModel
from strands_tools import use_aws

from dms_sentinel.config import Settings
from dms_sentinel.tools import (
    get_dms_status_raw,
    modify_dms_mapping,
    query_datadog_logs_raw,
    query_datadog_metrics_raw,
    restart_dms_task,
)

logger = logging.getLogger(__name__)


class DiagnosisDecision(BaseModel):
    anomaly_detected: bool = Field(
        description="Whether there is enough evidence of a pipeline anomaly."
    )
    root_cause: str = Field(description="Likely root cause in one sentence.")
    severity: Literal["low", "medium", "high"] = Field(
        description="Operational severity."
    )
    action: Literal["none", "restart_task", "update_mapping_and_restart"] = Field(
        description="Recommended automated action."
    )
    confidence: float = Field(ge=0.0, le=1.0, description="Model confidence [0,1].")
    updated_table_mappings_json: str | None = Field(
        default=None,
        description="If action is update_mapping_and_restart, provide valid DMS mappings JSON string.",
    )
    user_summary: str = Field(
        description="Short user-facing explanation of what happened and what to do."
    )


@dataclass
class RunOutcome:
    diagnosis: DiagnosisDecision
    actions_taken: list[dict]
    raw_context: dict


def _parse_tool_result(raw: str) -> dict:
    """Parse tool JSON result and return the dict."""
    return json.loads(raw)


def _tool_succeeded(result: dict) -> bool:
    """Check if a tool result indicates success."""
    return result.get("status") == "ok"


class DMSSentinelAgent:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._remediation_attempts = 0

        self.reasoning_agent = Agent(
            model=BedrockModel(
                model_id=settings.bedrock_model_id,
                region_name=settings.aws_region,
            ),
            tools=[use_aws],
            system_prompt=(
                "You are DMS Sentinel, a reliability engineer for AWS DMS CDC pipelines. "
                "Given DMS status and Datadog logs, detect failures, explain root cause, "
                "and recommend the safest minimal remediation. Prefer no-op over risky actions."
            ),
        )

    def reset_remediation_counter(self) -> None:
        """Reset after a successful remediation or when a new incident is detected."""
        self._remediation_attempts = 0

    def monitor_once(self) -> dict:
        dms = get_dms_status_raw(
            region=self.settings.aws_region,
            replication_task_arn=self.settings.dms_replication_task_arn,
        )
        logs = query_datadog_logs_raw(
            datadog_site=self.settings.datadog_site,
            datadog_api_key=self.settings.datadog_api_key,
            datadog_app_key=self.settings.datadog_app_key,
            logs_query=self.settings.datadog_logs_query,
            window_minutes=10,
            limit=self.settings.datadog_logs_limit,
        )
        metrics = query_datadog_metrics_raw(
            datadog_site=self.settings.datadog_site,
            datadog_api_key=self.settings.datadog_api_key,
            datadog_app_key=self.settings.datadog_app_key,
            metric_queries=self.settings.datadog_metrics_queries,
            window_minutes=15,
        )
        return {"dms": dms, "datadog_logs": logs, "datadog_metrics": metrics}

    def diagnose(self, context: dict) -> DiagnosisDecision:
        prompt = (
            "Analyze this CDC pipeline telemetry and return a structured decision.\n\n"
            "Constraints:\n"
            "- Do not recommend destructive actions.\n"
            "- Prefer action='none' if confidence < 0.7.\n"
            "- If recommending update_mapping_and_restart, provide fully valid DMS table_mappings JSON.\n\n"
            f"Context JSON:\n{json.dumps(context, default=str)}"
        )
        result = self.reasoning_agent(
            prompt,
            structured_output_model=DiagnosisDecision,
        )
        if result.structured_output is None:
            return DiagnosisDecision(
                anomaly_detected=False,
                root_cause="Structured output unavailable",
                severity="low",
                action="none",
                confidence=0.0,
                user_summary="No automated diagnosis available.",
            )
        return result.structured_output

    def remediate(self, decision: DiagnosisDecision) -> list[dict]:
        actions: list[dict] = []

        if not decision.anomaly_detected:
            self.reset_remediation_counter()
            return actions

        if self._remediation_attempts >= self.settings.max_remediation_attempts:
            actions.append(
                {
                    "status": "skipped",
                    "reason": "Max remediation attempts reached",
                    "attempts": self._remediation_attempts,
                }
            )
            return actions

        if decision.confidence < self.settings.remediation_confidence_threshold:
            actions.append(
                {
                    "status": "skipped",
                    "reason": "Confidence below threshold",
                    "confidence": decision.confidence,
                }
            )
            return actions

        if self.settings.dry_run:
            actions.append(
                {
                    "status": "dry_run",
                    "action": decision.action,
                    "message": "Dry-run mode enabled; no mutating AWS API called.",
                }
            )
            return actions

        if decision.action == "restart_task":
            self._remediation_attempts += 1
            result = _parse_tool_result(
                restart_dms_task(
                    region=self.settings.aws_region,
                    replication_task_arn=self.settings.dms_replication_task_arn,
                    start_replication_task_type="resume-processing",
                )
            )
            actions.append(result)
            if _tool_succeeded(result):
                self.reset_remediation_counter()
            else:
                logger.error("restart_dms_task failed: %s", result.get("message"))
            return actions

        if decision.action == "update_mapping_and_restart":
            if not decision.updated_table_mappings_json:
                actions.append(
                    {
                        "status": "error",
                        "reason": "Missing updated_table_mappings_json for mapping update action",
                    }
                )
                return actions

            self._remediation_attempts += 1

            update_result = _parse_tool_result(
                modify_dms_mapping(
                    region=self.settings.aws_region,
                    replication_task_arn=self.settings.dms_replication_task_arn,
                    table_mappings_json=decision.updated_table_mappings_json,
                )
            )
            actions.append(update_result)
            if not _tool_succeeded(update_result):
                logger.error("modify_dms_mapping failed: %s", update_result.get("message"))
                return actions

            restart_result = _parse_tool_result(
                restart_dms_task(
                    region=self.settings.aws_region,
                    replication_task_arn=self.settings.dms_replication_task_arn,
                    start_replication_task_type="resume-processing",
                )
            )
            actions.append(restart_result)
            if _tool_succeeded(restart_result):
                self.reset_remediation_counter()
            else:
                logger.error("restart_dms_task failed: %s", restart_result.get("message"))
            return actions

        actions.append({"status": "noop", "message": "No remediation needed"})
        return actions

    def run_once(self) -> RunOutcome:
        context = self.monitor_once()
        diagnosis = self.diagnose(context)
        actions = self.remediate(diagnosis)
        return RunOutcome(diagnosis=diagnosis, actions_taken=actions, raw_context=context)

    def run_loop(self, iterations: int | None = None) -> None:
        iteration = 0
        while True:
            iteration += 1
            outcome = self.run_once()
            print(
                json.dumps(
                    {
                        "iteration": iteration,
                        "diagnosis": outcome.diagnosis.model_dump(),
                        "actions_taken": outcome.actions_taken,
                    },
                    indent=2,
                )
            )

            if iterations is not None and iteration >= iterations:
                return
            time.sleep(self.settings.monitor_interval_seconds)
