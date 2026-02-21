# DMS Sentinel

**AI reliability engineer for AWS DMS CDC pipelines** — monitors, diagnoses, and autonomously remediates issues in Aurora PostgreSQL -> DMS -> S3 (Parquet) replication pipelines.

Built for the **AWS x Anthropic x Datadog GenAI Hackathon**.

![DMS Sentinel UI](UIScreen.png)

---

## Architecture

```
                          +---------------------------+
                          |   CopilotKit Chat UI      |
                          |   (Next.js, port 3000)    |
                          |                           |
                          |  Dashboard + Generative   |
                          |  UI tool cards + sidebar  |
                          +------------+--------------+
                                       |
                                  AG-UI Protocol
                                  /api/copilotkit
                                       |
                          +------------+--------------+
                          |  AG-UI Backend (FastAPI)   |
                          |  (Python, port 8000)       |
                          +------------+--------------+
                                       |
                          +------------+--------------+
                          |     Strands Agent          |
                          |  Amazon Bedrock Claude     |
                          +---+-------+-------+-------+
                              |       |       |
              +---------------+   +---+---+   +----------------+
              |                   |       |                     |
     +--------+--------+  +------+-----+ +------+-------+ +---+------------+
     | DMS Tools        |  | S3 Tools   | | DB Tools     | | Datadog        |
     | (boto3)          |  | (boto3 +   | | (psycopg2)   | | (MCP + API)    |
     |                  |  |  pyarrow)  | |              | |                |
     | - get_status     |  | - check_s3 | | - compare    | | - search logs  |
     | - restart_task   |  | - preview  | |   source vs  | | - query metrics|
     | - update_mapping |  |   parquet  | |   target     | | - get monitors |
     | - check_instance |  |            | |              | | - manage       |
     +--------+---------+  +------+-----+ +------+-------+ |   monitors     |
              |                   |              |          +---+------------+
              |                   |              |              |
     +--------+-------------------+--------------+--------------+--------+
     |                    AWS Infrastructure (Terraform)                  |
     |                                                                    |
     |  Aurora PostgreSQL ----> DMS Replication ----> S3 Bucket          |
     |  (CDC source)           Instance (CDC)        (Parquet target)    |
     |                                                                    |
     |  VPC + private subnets + S3 VPC gateway endpoint                  |
     +--------------------------------------------------------------------+
```

### Data Flow

```
Aurora PostgreSQL (source) --> DMS CDC Replication --> S3 Parquet (target)
       |                            |                        |
       |  Logical replication       |  Full-load + CDC       |  Parquet files
       |  enabled                   |  task auto-starts      |  per table
       v                            v                        v
  3 tables:                   Replication             public/users/
  users, orders,              instance                public/orders/
  transactions                (dms.t3.medium)         public/transactions/
```

### Agent Loop

```
Monitor -----> Diagnose -----> Remediate -----> Verify
   |               |               |               |
   |  Check DMS    |  Bedrock      |  Restart      |  Confirm
   |  status,      |  Claude       |  task,        |  pipeline
   |  Datadog      |  reasons      |  update       |  is healthy
   |  logs/metrics |  about root   |  mappings,    |  again
   |               |  cause        |  or escalate  |
   +---------------+---------------+---------------+
                                         |
                              Max 3 attempts, then
                              escalate to human
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | Next.js 16, React 19, CopilotKit, Tailwind CSS |
| **Agent Protocol** | AG-UI (CopilotKit <-> Strands) |
| **Agent Framework** | Strands Agents SDK |
| **LLM** | Claude 3.5 Sonnet via Amazon Bedrock |
| **Observability** | Datadog (LLM Observability, dashboards, monitors, MCP) |
| **Infrastructure** | Terraform (VPC, RDS, DMS, S3, IAM) |
| **AWS Services** | Aurora PostgreSQL, DMS, S3, Bedrock |
| **Python Tools** | boto3, psycopg2, pyarrow, datadog-api-client |

---

## Project Structure

```
.
├── dms-sentinel/                 # Next.js frontend + AG-UI backend
│   ├── src/app/
│   │   ├── page.tsx              # Dashboard, generative UI tool cards
│   │   ├── layout.tsx            # CopilotKit provider
│   │   ├── globals.css           # Dark/light theme
│   │   └── api/copilotkit/       # AG-UI proxy route
│   ├── src/components/
│   │   └── default-tool-ui.tsx   # Fallback tool card
│   └── agent/
│       └── main.py               # AG-UI backend (FastAPI + Strands Agent)
│
├── dms_sentinel/                 # Core Python package
│   ├── config.py                 # Settings from environment
│   ├── tools.py                  # DMS, S3, Datadog, DB tools
│   ├── agent.py                  # Standalone agent loop
│   └── main.py                   # CLI entry point
│
├── infra/                        # Terraform infrastructure
│   ├── networking.tf             # VPC, subnets, security groups
│   ├── rds.tf                    # Aurora PostgreSQL
│   ├── dms.tf                    # DMS instance, endpoints, task
│   ├── s3.tf                     # Target Parquet bucket
│   ├── iam.tf                    # DMS roles and policies
│   ├── datadog.tf                # Dashboard + monitors
│   └── seed.sql                  # Sample data (users, orders, transactions)
│
├── scripts/                      # Demo and helper scripts
│   ├── create-dashboard.py       # Datadog dashboard automation
│   ├── demo-break.sh             # Inject chaos into pipeline
│   ├── demo-reset.sh             # Restore clean state
│   └── demo-status.sh            # Quick pipeline status check
│
├── chaos.py                      # Chaos engineering (schema drift, bad data)
├── pyproject.toml                # Python dependencies
└── justfile                      # Task runner
```

---

## Quick Start

### Prerequisites

- Python 3.12+ with [uv](https://docs.astral.sh/uv/)
- Node.js 18+ with npm
- AWS credentials configured (`us-west-2`)
- Datadog API + App keys
- Terraform (for infrastructure)

### 1. Deploy Infrastructure

```bash
cd infra/
cp terraform.tfvars.example terraform.tfvars   # Fill in your values
terraform init && terraform apply

# Seed the source database
psql -h <aurora_endpoint> -U sentinel_admin -d sentinel -f seed.sql
```

### 2. Configure Environment

```bash
cp .env.example .env   # Then fill in:
# AWS_REGION, DMS_REPLICATION_TASK_ARN, DMS_REPLICATION_INSTANCE_ARN
# S3_TARGET_BUCKET, RDS_ENDPOINT, DB_NAME, DB_USERNAME, DB_PASSWORD
# DATADOG_API_KEY, DATADOG_APP_KEY, DATADOG_SITE
# BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
```

### 3. Install Dependencies

```bash
uv sync          # Python (root)
cd dms-sentinel && npm install   # Frontend
cd agent && uv sync              # AG-UI backend
```

### 4. Run

```bash
cd dms-sentinel
npm run dev      # Starts UI (port 3000) + agent backend (port 8000)
```

Open [http://localhost:3000](http://localhost:3000) and start chatting with the agent.

---

## Agent Capabilities

| Tool | Description |
|------|-------------|
| `get_pipeline_status` | Check DMS task state, replication stats, table statistics |
| `restart_pipeline` | Safely restart DMS task (resume-processing mode) |
| `update_table_mappings` | Modify DMS table-mapping configuration |
| `check_s3_output` | List Parquet files in S3, verify data delivery |
| `compare_pipeline_data` | Compare row counts between Aurora source and S3 target |
| `check_instance_health` | DMS replication instance status, storage, events |
| `preview_parquet` | Read Parquet file schema and sample rows from S3 |
| `manage_monitor` | Create or update Datadog monitors |
| **Datadog MCP** | Search logs, query metrics, list monitors, check incidents |

### Safety Guardrails

- Max **3 remediation attempts** before escalating to a human operator
- **Never modifies the source database** — only DMS configurations
- Prefers **no action** over risky changes when confidence is low
- Restart uses **resume-processing** mode to preserve CDC checkpoint

---

## Demo Script

```bash
# 1. Start the app
cd dms-sentinel && npm run dev

# 2. In the chat, ask: "What's the current pipeline status?"
#    Agent checks DMS task and reports health

# 3. Inject chaos (in another terminal)
python chaos.py

# 4. Ask: "Diagnose the issue and fix it."
#    Agent detects the failure, correlates with Datadog, and remediates

# 5. Ask: "Compare source vs target row counts"
#    Agent verifies data integrity after remediation
```
