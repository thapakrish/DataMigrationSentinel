from __future__ import annotations

import logging
import os
from dataclasses import dataclass

logger = logging.getLogger(__name__)


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    aws_region: str
    bedrock_model_id: str
    dms_replication_task_arn: str
    monitor_interval_seconds: int
    max_remediation_attempts: int
    remediation_confidence_threshold: float
    datadog_site: str
    datadog_api_key: str
    datadog_app_key: str
    datadog_logs_query: str
    datadog_logs_limit: int
    datadog_metrics_queries: tuple[str, ...]
    s3_target_bucket: str
    dry_run: bool
    dms_replication_instance_arn: str
    rds_endpoint: str
    rds_port: int
    db_name: str
    db_username: str
    db_password: str

    @classmethod
    def from_env(cls) -> "Settings":
        task_arn = os.getenv("DMS_REPLICATION_TASK_ARN", "").strip()
        if not task_arn:
            raise ValueError("DMS_REPLICATION_TASK_ARN is required.")

        settings = cls(
            aws_region=os.getenv("AWS_REGION", "us-west-2"),
            bedrock_model_id=os.getenv(
                "BEDROCK_MODEL_ID",
                "anthropic.claude-3-5-sonnet-20241022-v2:0",
            ),
            dms_replication_task_arn=task_arn,
            monitor_interval_seconds=int(os.getenv("MONITOR_INTERVAL_SECONDS", "30")),
            max_remediation_attempts=int(os.getenv("MAX_REMEDIATION_ATTEMPTS", "3")),
            remediation_confidence_threshold=float(
                os.getenv("REMEDIATION_CONFIDENCE_THRESHOLD", "0.7")
            ),
            datadog_site=os.getenv("DATADOG_SITE", "datadoghq.com"),
            datadog_api_key=os.getenv("DATADOG_API_KEY", ""),
            datadog_app_key=os.getenv("DATADOG_APP_KEY", ""),
            datadog_logs_query=os.getenv("DATADOG_LOGS_QUERY", "service:dms OR source:dms"),
            datadog_logs_limit=int(os.getenv("DATADOG_LOGS_LIMIT", "50")),
            datadog_metrics_queries=tuple(
                q.strip()
                for q in os.getenv(
                    "DATADOG_METRICS_QUERIES",
                    "avg:aws.dms.cdc_latency_source{*},"
                    "avg:aws.dms.cdc_latency_target{*},"
                    "avg:aws.dms.cdc_throughput_rows_source{*},"
                    "avg:aws.dms.cdc_throughput_rows_target{*}",
                ).split(",")
                if q.strip()
            ),
            s3_target_bucket=os.getenv("S3_BUCKET_NAME", ""),
            dry_run=_as_bool(os.getenv("DRY_RUN"), default=True),
            dms_replication_instance_arn=os.getenv("DMS_REPLICATION_INSTANCE_ARN", ""),
            rds_endpoint=os.getenv("RDS_ENDPOINT", ""),
            rds_port=int(os.getenv("RDS_PORT", "5432")),
            db_name=os.getenv("DB_NAME", ""),
            db_username=os.getenv("DB_USERNAME", ""),
            db_password=os.getenv("DB_PASSWORD", ""),
        )

        if not settings.datadog_api_key or not settings.datadog_app_key:
            logger.warning(
                "DATADOG_API_KEY or DATADOG_APP_KEY not set. "
                "Agent will run without Datadog log telemetry."
            )

        return settings
