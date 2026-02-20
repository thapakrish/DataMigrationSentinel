# DMS Sentinel — Implementation Plan

This document outlines the step-by-step implementation plan for building **DMS Sentinel** for the AWS x Anthropic x Datadog GenAI Hackathon.

## Phase 1: Infrastructure Setup (Terraform)
*Estimated Time: 1.5 Hours*

**Goal:** Provision the underlying data pipeline that the agent will monitor.
*   **Networking:** Set up VPC, Subnets, and Security Groups.
*   **Source:** Provision an Amazon Aurora PostgreSQL cluster with a sample schema (`users`, `orders`, `transactions`).
*   **Target:** Provision an Amazon S3 Bucket to receive Parquet files.
*   **Pipeline (AWS DMS):**
    *   Create IAM roles for DMS (`dms-vpc-role`, `dms-cloudwatch-logs-role`, S3 access).
    *   Provision a DMS Replication Instance.
    *   Create Source (Aurora) and Target (S3) Endpoints.
    *   Create a DMS Replication Task (CDC mode) with basic table mapping rules.

## Phase 2: Agent Development (Python + Strands + Bedrock)
*Estimated Time: 2.0 Hours*

**Goal:** Build the core reasoning engine using Strands Agents SDK and Amazon Bedrock (Claude).
*   **Setup:** Initialize the Python project and install dependencies (`strands-sdk`, `boto3`, `datadog-api-client`, `ddtrace`).
*   **Tool Creation:**
    *   `query_datadog`: Connect to Datadog MCP to fetch DMS CloudWatch metrics and task error logs.
    *   `get_dms_status`: Use `boto3` to get current task status and table statistics.
    *   `modify_dms_mapping`: Use `boto3` to inject JSON transformation rules (e.g., type casting, column renaming) into the DMS task.
    *   `restart_dms_task`: Safely pause and resume the task to apply new configurations.
*   **Agent Graph (Monitor → Diagnose → Remediate):**
    *   **Monitor:** Periodically poll Datadog for anomalies or task failures.
    *   **Diagnose:** Pass logs and stats to Claude to determine the root cause (e.g., schema drift).
    *   **Remediate:** Decide on the fix (e.g., add a transformation rule) and execute it via the AWS tools.
*   **Guardrails:** Implement logic to prevent infinite loops (max 3 retries) and ensure the agent only modifies DMS configs, never the source database.

## Phase 3: Frontend Interface (Next.js + CopilotKit)
*Estimated Time: 1.0 Hour*

**Goal:** Provide a chat interface for users to interact with the agent.
*   **Setup:** Initialize a Next.js application using the CopilotKit + Strands starter template.
*   **Integration:** Connect the CopilotKit frontend to the Strands Python backend (AG-UI protocol).
*   **UI Features:**
    *   Chat interface to issue commands ("Start monitoring my pipeline", "Fix the failing task").
    *   Display real-time agent state (Monitor/Diagnose/Remediate phases).
    *   Show structured outputs (e.g., showing the diff of the applied DMS mapping rule).

## Phase 4: Chaos Engineering & Testing
*Estimated Time: 1.0 Hour*

**Goal:** Prove the agent works by intentionally breaking the pipeline.
*   **Chaos Script:** Write a Python script (`chaos.py`) that connects to the Aurora database and injects breaking changes:
    *   Alter a column type (e.g., `INTEGER` to `VARCHAR`).
    *   Drop a required column.
    *   Insert malformed data.
*   **End-to-End Test:** Run the chaos script, watch the DMS task fail, and verify that the agent autonomously detects, diagnoses, and remediates the pipeline so that new Parquet files resume landing in S3.

## Phase 5: Observability & Polish (Datadog)
*Estimated Time: 0.5 Hours*

**Goal:** Fulfill the Datadog track requirements and prepare for judging.
*   **LLM Observability:** Run the agent using `ddtrace-run python agent.py` to auto-instrument Bedrock calls.
*   **Dashboards:** Ensure the Datadog UI displays:
    *   DMS metrics (replication lag, error rates).
    *   Agent traces (showing Claude's reasoning steps, token usage, and latency).
*   **Demo Prep:** Rehearse the 3-minute demo script outlined in the design doc.
