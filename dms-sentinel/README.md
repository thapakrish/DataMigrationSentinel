# DMS Sentinel — CopilotKit + Strands AG-UI

Chat-driven dashboard for the DMS Sentinel agent. Uses [CopilotKit](https://copilotkit.ai) (Next.js) for the frontend and [Strands](https://strandsagents.com) with AG-UI protocol for the Python backend.

## Prerequisites

- Node.js 20+
- Python 3.12+ with [uv](https://docs.astral.sh/uv/)
- AWS credentials configured (for Bedrock + DMS access)
- A `.env` file at the **project root** (parent directory) with:

```env
AWS_REGION=us-west-2
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
DMS_REPLICATION_TASK_ARN=arn:aws:dms:...
DATADOG_API_KEY=...
DATADOG_APP_KEY=...
DATADOG_SITE=datadoghq.com
DRY_RUN=true
```

## Getting Started

1. Install dependencies:
```bash
npm install
```

> This also installs the agent's Python dependencies via the `install:agent` postinstall script.

2. Start both frontend and backend:
```bash
npm run dev
```

- UI: http://localhost:3000
- Agent: http://localhost:8000

## Available Scripts

- `dev` — Start UI + agent concurrently
- `dev:ui` — Start only the Next.js UI
- `dev:agent` — Start only the Strands agent backend
- `build` — Production build of the Next.js app
- `install:agent` — Install Python deps for the agent

## Architecture

```
Next.js UI (:3000) → /api/copilotkit → AG-UI → Strands Agent (:8000)
                                                  ├── get_pipeline_status
                                                  ├── check_logs
                                                  ├── check_metrics
                                                  ├── update_table_mappings
                                                  └── restart_pipeline
```

The agent backend (`agent/main.py`) imports tools from the `dms_sentinel` Python package (installed as an editable path dependency) and wraps them with config-aware closures so the LLM invokes them without passing credentials.

## Troubleshooting

**Agent connection issues**: Make sure the agent is running on port 8000 and your `.env` is at the project root.

**Python import errors**:
```bash
cd agent && uv sync
```
