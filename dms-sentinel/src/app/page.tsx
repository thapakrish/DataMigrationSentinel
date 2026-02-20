"use client";

import {
  useDefaultTool,
  useRenderToolCall,
  useCoAgent,
} from "@copilotkit/react-core";
import { CopilotSidebar } from "@copilotkit/react-ui";
import { useEffect, useState } from "react";
import { DefaultToolComponent } from "@/components/default-tool-ui";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface Diagnosis {
  rootCause: string;
  severity: "low" | "medium" | "high";
  confidence: number;
  summary: string;
  action: string;
}

interface ActionRecord {
  type: string;
  status: string;
  timestamp: string;
  message: string;
}

interface SentinelState {
  pipelineStatus: "healthy" | "degraded" | "failed" | "unknown";
  lastDiagnosis: Diagnosis | null;
  recentActions: ActionRecord[];
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default function DmsSentinelPage() {
  // Shared agent state
  const { state } = useCoAgent<SentinelState>({
    name: "strands_agent",
    initialState: {
      pipelineStatus: "unknown",
      lastDiagnosis: null,
      recentActions: [],
    },
  });

  // Generative UI: render a status card when get_pipeline_status is called
  useRenderToolCall({
    name: "get_pipeline_status",
    parameters: [],
    render: (props) => <PipelineStatusToolCard status={props.status} result={props.result} />,
  });

  // Default tool rendering for all other tools
  useDefaultTool({
    render: (props) => (
      <DefaultToolComponent themeColor="#3b82f6" {...props} />
    ),
  });

  return (
    <main className="grid-bg min-h-screen">
      <CopilotSidebar
        clickOutsideToClose={false}
        defaultOpen={true}
        labels={{
          title: "DMS Sentinel",
          initial:
            "I'm DMS Sentinel, your AI reliability engineer for DMS CDC pipelines. Ask me to check pipeline status, investigate issues, or perform remediation.",
        }}
        suggestions={[
          {
            title: "Full Health Check",
            message: "Run a full health check: get DMS task status, verify S3 delivery, check replication instance health, compare source vs target row counts, and scan Datadog logs and metrics for anomalies. Give me a single summary with any issues found.",
          },
          {
            title: "Data Integrity Audit",
            message: "Compare row counts between Aurora source and S3 Parquet target for users, orders, and transactions tables. Then preview sample rows from the latest Parquet file so I can visually confirm the data looks correct.",
          },
          {
            title: "Why Did Replication Stop?",
            message: "The pipeline might be stopped or failing. Check the DMS task status, pull the last failure message, look at replication instance events from the last 30 minutes, and search Datadog logs for DMS errors. Diagnose the root cause and recommend next steps.",
          },
          {
            title: "Lag & Throughput Report",
            message: "Query Datadog for CDC replication lag (source and target latency) and throughput metrics over the last 15 minutes. Also check if any Datadog monitors are alerting. Summarize whether replication is keeping up or falling behind.",
          },
          {
            title: "Set Up Lag Alert",
            message: "Create a Datadog monitor that alerts when CDC replication lag exceeds 5 minutes (warning at 3 minutes). Name it 'DMS Sentinel — CDC Lag Alert' and include a message recommending the operator check DMS task status.",
          },
          {
            title: "Restart & Verify",
            message: "Restart the DMS replication task safely using resume-processing, then wait a moment and verify it's running: check the task status, confirm new Parquet files are landing in S3, and compare source vs target row counts to make sure data is flowing.",
          },
          {
            title: "Instance Capacity Check",
            message: "Check the DMS replication instance health — status, instance class, allocated storage, free storage, and engine version. Are there any recent events or warnings? Is the instance at risk of running out of storage?",
          },
          {
            title: "Show Me the Data",
            message: "List recent Parquet files in S3, then preview the schema and first 10 rows from the most recent file for each table (users, orders, transactions). I want to see what the replicated data actually looks like.",
          },
        ]}
      >
        <Dashboard state={state} />
      </CopilotSidebar>
    </main>
  );
}

// ---------------------------------------------------------------------------
// Dashboard
// ---------------------------------------------------------------------------

function Dashboard({ state: rawState }: { state: SentinelState }) {
  const state: SentinelState = rawState ?? {
    pipelineStatus: "unknown",
    lastDiagnosis: null,
    recentActions: [],
  };
  const [now, setNow] = useState<string>("");

  useEffect(() => {
    const update = () =>
      setNow(
        new Date().toLocaleTimeString("en-US", {
          hour12: false,
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        })
      );
    update();
    const id = setInterval(update, 1000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="min-h-screen p-6 lg:p-10">
      {/* Header */}
      <header className="flex items-center justify-between mb-10">
        <div className="flex items-center gap-4">
          <div className="w-10 h-10 rounded-lg bg-[var(--bg-card)] border border-[var(--border-subtle)] flex items-center justify-center">
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="var(--blue-accent)"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            </svg>
          </div>
          <div>
            <h1
              className="text-xl font-bold tracking-wider uppercase"
              style={{ fontFamily: "var(--font-display)" }}
            >
              DMS Sentinel
            </h1>
            <p
              className="text-xs tracking-widest uppercase"
              style={{
                color: "var(--text-muted)",
                fontFamily: "var(--font-mono)",
              }}
            >
              Pipeline Operations
            </p>
          </div>
        </div>

        <div
          className="flex items-center gap-3 text-sm"
          style={{
            color: "var(--text-secondary)",
            fontFamily: "var(--font-mono)",
          }}
        >
          <span className="opacity-60">UTC</span>
          <span className="tabular-nums">{now}</span>
        </div>
      </header>

      {/* Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <PipelineStatusCard status={state.pipelineStatus} />
        <DiagnosisCard diagnosis={state.lastDiagnosis} />
        <ActionsCard actions={state.recentActions} />
      </div>

      {/* Footer */}
      <footer
        className="mt-10 pt-6 border-t text-xs text-center"
        style={{
          borderColor: "var(--border-subtle)",
          color: "var(--text-muted)",
          fontFamily: "var(--font-mono)",
        }}
      >
        Aurora PostgreSQL &rarr; DMS (CDC) &rarr; S3 Parquet
      </footer>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Pipeline Status Card
// ---------------------------------------------------------------------------

const STATUS_CONFIG = {
  healthy: {
    color: "var(--green-glow)",
    label: "HEALTHY",
    description: "Pipeline is replicating normally.",
  },
  degraded: {
    color: "var(--amber-glow)",
    label: "DEGRADED",
    description: "Pipeline is running with issues.",
  },
  failed: {
    color: "var(--red-glow)",
    label: "FAILED",
    description: "Pipeline has stopped or errored.",
  },
  unknown: {
    color: "var(--text-muted)",
    label: "UNKNOWN",
    description: 'Ask the agent to check status.',
  },
} as const;

function PipelineStatusCard({
  status,
}: {
  status: SentinelState["pipelineStatus"];
}) {
  const cfg = STATUS_CONFIG[status] ?? STATUS_CONFIG.unknown;

  return (
    <div
      className="relative overflow-hidden rounded-xl border p-6 scanline"
      style={{
        backgroundColor: "var(--bg-card)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <div className="flex items-center gap-3 mb-4">
        <div
          className="w-3 h-3 rounded-full status-pulse"
          style={{ color: cfg.color, backgroundColor: cfg.color }}
        />
        <h2
          className="text-xs font-semibold tracking-widest uppercase"
          style={{
            color: "var(--text-secondary)",
            fontFamily: "var(--font-mono)",
          }}
        >
          Pipeline Status
        </h2>
      </div>

      <p
        className="text-3xl font-bold tracking-wide mb-2"
        style={{ color: cfg.color, fontFamily: "var(--font-display)" }}
      >
        {cfg.label}
      </p>
      <p
        className="text-sm"
        style={{ color: "var(--text-secondary)", fontFamily: "var(--font-mono)" }}
      >
        {cfg.description}
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Diagnosis Card
// ---------------------------------------------------------------------------

const SEVERITY_COLOR = {
  low: "var(--green-glow)",
  medium: "var(--amber-glow)",
  high: "var(--red-glow)",
} as const;

function DiagnosisCard({ diagnosis }: { diagnosis: Diagnosis | null }) {
  return (
    <div
      className="rounded-xl border p-6"
      style={{
        backgroundColor: "var(--bg-card)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <h2
        className="text-xs font-semibold tracking-widest uppercase mb-4"
        style={{
          color: "var(--text-secondary)",
          fontFamily: "var(--font-mono)",
        }}
      >
        Last Diagnosis
      </h2>

      {diagnosis ? (
        <div className="space-y-3">
          <p
            className="text-sm leading-relaxed"
            style={{ color: "var(--text-primary)" }}
          >
            {diagnosis.summary}
          </p>

          <div className="flex flex-wrap gap-3">
            <Badge
              label="Severity"
              value={diagnosis.severity.toUpperCase()}
              color={SEVERITY_COLOR[diagnosis.severity]}
            />
            <Badge
              label="Confidence"
              value={`${Math.round(diagnosis.confidence * 100)}%`}
              color="var(--blue-accent)"
            />
            <Badge
              label="Action"
              value={diagnosis.action.replace(/_/g, " ")}
              color="var(--text-secondary)"
            />
          </div>

          <p
            className="text-xs mt-2"
            style={{
              color: "var(--text-muted)",
              fontFamily: "var(--font-mono)",
            }}
          >
            Root cause: {diagnosis.rootCause}
          </p>
        </div>
      ) : (
        <p
          className="text-sm italic"
          style={{
            color: "var(--text-muted)",
            fontFamily: "var(--font-mono)",
          }}
        >
          No diagnosis yet. Ask the agent to investigate.
        </p>
      )}
    </div>
  );
}

function Badge({
  label,
  value,
  color,
}: {
  label: string;
  value: string;
  color: string;
}) {
  return (
    <div
      className="flex items-center gap-2 rounded-md border px-2 py-1"
      style={{
        borderColor: "var(--border-accent)",
        fontFamily: "var(--font-mono)",
      }}
    >
      <span className="text-[10px] uppercase" style={{ color: "var(--text-muted)" }}>
        {label}
      </span>
      <span className="text-xs font-semibold" style={{ color }}>
        {value}
      </span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Recent Actions Card
// ---------------------------------------------------------------------------

function ActionsCard({ actions }: { actions: ActionRecord[] }) {
  const items = actions ?? [];

  return (
    <div
      className="rounded-xl border p-6"
      style={{
        backgroundColor: "var(--bg-card)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <h2
        className="text-xs font-semibold tracking-widest uppercase mb-4"
        style={{
          color: "var(--text-secondary)",
          fontFamily: "var(--font-mono)",
        }}
      >
        Recent Actions
      </h2>

      {items.length > 0 ? (
        <div className="space-y-3 max-h-48 overflow-y-auto">
          {items.map((action, i) => (
            <div
              key={i}
              className="flex items-start gap-3 text-sm border-l-2 pl-3"
              style={{ borderColor: "var(--border-accent)" }}
            >
              <div className="flex-1 min-w-0">
                <p
                  className="font-medium truncate"
                  style={{ color: "var(--text-primary)" }}
                >
                  {action.type}
                </p>
                <p
                  className="text-xs truncate"
                  style={{
                    color: "var(--text-muted)",
                    fontFamily: "var(--font-mono)",
                  }}
                >
                  {action.message}
                </p>
              </div>
              <span
                className="text-[10px] uppercase whitespace-nowrap px-2 py-0.5 rounded"
                style={{
                  backgroundColor: "var(--bg-surface)",
                  color:
                    action.status === "ok"
                      ? "var(--green-glow)"
                      : "var(--text-muted)",
                  fontFamily: "var(--font-mono)",
                }}
              >
                {action.status}
              </span>
            </div>
          ))}
        </div>
      ) : (
        <p
          className="text-sm italic"
          style={{
            color: "var(--text-muted)",
            fontFamily: "var(--font-mono)",
          }}
        >
          No actions taken yet.
        </p>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Generative UI: Status card shown in chat when get_pipeline_status runs
// ---------------------------------------------------------------------------

function PipelineStatusToolCard({
  status,
  result,
}: {
  status: string;
  result: unknown;
}) {
  const isComplete = status === "complete";
  let taskStatus = "unknown";

  if (isComplete && result) {
    try {
      const parsed =
        typeof result === "string" ? JSON.parse(result) : result;
      taskStatus = parsed?.task?.status ?? "unknown";
    } catch {
      // ignore parse errors
    }
  }

  const statusColor =
    taskStatus === "running"
      ? "var(--green-glow)"
      : taskStatus === "stopped" || taskStatus === "failed"
        ? "var(--red-glow)"
        : "var(--amber-glow)";

  return (
    <div
      className="rounded-lg border p-4 my-2 max-w-sm"
      style={{
        backgroundColor: "var(--bg-card)",
        borderColor: "var(--border-subtle)",
        fontFamily: "var(--font-mono)",
      }}
    >
      <div className="flex items-center gap-2 mb-2">
        {isComplete ? (
          <div
            className="w-2 h-2 rounded-full"
            style={{ backgroundColor: statusColor }}
          />
        ) : (
          <div className="w-2 h-2 rounded-full bg-blue-400 animate-pulse" />
        )}
        <span className="text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--text-secondary)" }}>
          {isComplete ? "Pipeline Status" : "Checking pipeline..."}
        </span>
      </div>
      {isComplete && (
        <p className="text-lg font-bold" style={{ color: statusColor }}>
          {taskStatus.toUpperCase()}
        </p>
      )}
    </div>
  );
}
