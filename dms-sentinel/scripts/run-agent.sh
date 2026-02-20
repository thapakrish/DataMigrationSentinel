#!/bin/bash

# Navigate to the agent directory
cd "$(dirname "$0")/../agent" || exit 1

# Map DATADOG_API_KEY to DD_API_KEY if not already set (ddtrace expects DD_ prefix)
export DD_API_KEY="${DD_API_KEY:-$DATADOG_API_KEY}"
export DD_SITE="${DD_SITE:-${DATADOG_SITE:-datadoghq.com}}"
export DD_SERVICE="dms-sentinel"
export DD_ENV="hackathon"

# Enable Bedrock LLM Observability
export DD_TRACE_ENABLED=true
export DD_BOTOCORE_ENABLED=true

# Run the agent with Datadog LLM Observability tracing
# ddtrace-run auto-instruments Bedrock calls, captures token usage, latency, cost
uv run ddtrace-run python main.py
