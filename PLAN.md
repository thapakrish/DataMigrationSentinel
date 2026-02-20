# DMS Sentinel — Implementation Plan

This document outlines the step-by-step implementation plan for building **DMS Sentinel** for the AWS x Anthropic x Datadog GenAI Hackathon.

## Phase 1: Infrastructure Setup (Terraform)
*Estimated Time: 1.5 Hours*

**Goal:** Provision the underlying data pipeline that the agent will monitor.
*   **Networking:** Set up VPC, Subnets, and Security Groups.
*   **Source Database:** Provision an Amazon Aurora PostgreSQL cluster.
    *   Enable logical replication (`rds.logical_replication = 1`) via a custom cluster parameter group (required for DMS CDC).
*   **Seed Schema & Data:** Create a SQL seed script (`seed.sql`) that the agent will later protect:
    *   `users` table — `id SERIAL PK, name VARCHAR(100) NOT NULL, email VARCHAR(255) NOT NULL, age INTEGER, created_at TIMESTAMP`
    *   `orders` table — `id SERIAL PK, user_id INTEGER FK, amount DECIMAL(10,2) NOT NULL, discount DECIMAL(5,2) DEFAULT 0, status VARCHAR(20) DEFAULT 'pending', created_at TIMESTAMP`
    *   `transactions` table — `id SERIAL PK, order_id INTEGER FK, payment_method VARCHAR(50), amount DECIMAL(10,2) NOT NULL, processed_at TIMESTAMP`
    *   Insert ~100 sample rows per table so DMS has data to replicate on initial full load.
    *   Run seed script against Aurora after cluster is available (via `null_resource` provisioner or manual step).
*   **Target:** Provision an Amazon S3 Bucket to receive Parquet files.
*   **Pipeline (AWS DMS):**
    *   Create IAM roles for DMS (`dms-vpc-role`, `dms-cloudwatch-logs-role`, S3 access). Skip creation if roles already exist (assume pre-existing roles are valid). If DMS errors on role permissions, manually attach policies rather than Terraform-managing external role attachments.
    *   Provision a DMS Replication Instance.
    *   Create Source (Aurora) and Target (S3/Parquet) Endpoints.
    *   Create a DMS Replication Task (full-load + CDC mode) with table mapping rules for `public` schema.

## Phase 2: Agent Development (Python + Strands + Bedrock)
*Estimated Time: 2.0 Hours*

**Goal:** Build the core reasoning engine using Strands Agents SDK and Amazon Bedrock (Claude).
*   **Setup:** Initialize the Python project and install dependencies (`strands-agents`, `strands-agents-tools`, `boto3`, `datadog-api-client`).
*   **Datadog Integration — Architecture Decision:**
    *   The autonomous monitoring loop uses the `datadog-api-client` SDK (with REST/urllib fallback) for programmatic metric/log queries. This is intentional: the agent's `monitor_once()` cycle needs structured, parseable responses on a timer — not interactive chat.
    *   The Datadog **MCP server** is used in Phase 3 via CopilotKit, where a human operator can issue ad-hoc queries ("show me DMS latency for the last hour") through the chat UI. MCP is the right fit for interactive, human-in-the-loop exploration.
*   **Tool Creation:**
    *   `query_datadog_logs` / `query_datadog_metrics`: Fetch DMS logs and CDC metrics via `datadog-api-client` SDK (REST fallback for logs).
    *   `get_dms_status`: Use `boto3` to get current task status and table statistics.
    *   `modify_dms_mapping`: Use `boto3` to inject JSON transformation rules (e.g., type casting, column renaming) into the DMS task.
    *   `restart_dms_task`: Safely pause and resume the task to apply new configurations.
*   **Agent Graph (Monitor → Diagnose → Remediate):**
    *   **Monitor:** Periodically query Datadog logs/metrics and DMS status for anomalies or task failures.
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
