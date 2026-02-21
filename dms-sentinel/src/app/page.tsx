"use client";

import {
  useDefaultTool,
  useRenderToolCall,
  useCoAgent,
} from "@copilotkit/react-core";
import { CopilotSidebar } from "@copilotkit/react-ui";
import { useCallback, useEffect, useState } from "react";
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
// Helpers
// ---------------------------------------------------------------------------

function safeParse(result: unknown): Record<string, unknown> | null {
  if (!result) return null;
  try {
    return typeof result === "string" ? JSON.parse(result) : (result as Record<string, unknown>);
  } catch {
    return null;
  }
}

/** Shared card shell used by all in-chat tool cards. */
function ToolCard({
  label,
  accentColor = "var(--blue-accent)",
  isRunning,
  children,
}: {
  label: string;
  accentColor?: string;
  isRunning: boolean;
  children: React.ReactNode;
}) {
  return (
    <div
      className="rounded-lg my-3 max-w-sm w-full overflow-hidden"
      style={{
        backgroundColor: "var(--bg-card)",
        border: `1px solid ${isRunning ? accentColor : "var(--border-subtle)"}`,
        fontFamily: "var(--font-mono)",
        transition: "border-color 0.3s ease",
      }}
    >
      {/* Header bar */}
      <div
        className="flex items-center gap-2 px-3 py-2"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
        {isRunning ? (
          <div
            className="w-2 h-2 rounded-full animate-pulse"
            style={{ backgroundColor: accentColor }}
          />
        ) : (
          <div
            className="w-2 h-2 rounded-full"
            style={{ backgroundColor: accentColor }}
          />
        )}
        <span
          className="text-[10px] font-semibold tracking-widest uppercase"
          style={{ color: "var(--text-secondary)" }}
        >
          {label}
        </span>
      </div>
      {/* Body */}
      <div className="px-3 py-2.5">{children}</div>
    </div>
  );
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

  // -- Generative UI: rich cards rendered in chat for each tool call ----------

  useRenderToolCall({
    name: "get_pipeline_status",
    parameters: [],
    render: (props) => <PipelineStatusToolCard status={props.status} result={props.result} />,
  });

  useRenderToolCall({
    name: "compare_pipeline_data",
    parameters: [],
    render: (props) => <CompareToolCard status={props.status} result={props.result} />,
  });

  useRenderToolCall({
    name: "check_instance_health",
    parameters: [],
    render: (props) => <InstanceHealthToolCard status={props.status} result={props.result} />,
  });

  useRenderToolCall({
    name: "preview_parquet",
    parameters: [],
    render: (props) => <ParquetPreviewToolCard status={props.status} result={props.result} />,
  });

  useRenderToolCall({
    name: "check_s3_output",
    parameters: [],
    render: (props) => <S3OutputToolCard status={props.status} result={props.result} />,
  });

  useRenderToolCall({
    name: "manage_monitor",
    parameters: [],
    render: (props) => <MonitorToolCard status={props.status} result={props.result} />,
  });

  useRenderToolCall({
    name: "restart_pipeline",
    parameters: [],
    render: (props) => <RestartToolCard status={props.status} result={props.result} />,
  });

  // Default fallback for any tool without a dedicated card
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
            "DMS Sentinel online. I monitor your Aurora PostgreSQL \u2192 DMS \u2192 S3 pipeline. Ask me to run diagnostics, compare source vs target data, preview Parquet files, or set up Datadog alerts.",
          placeholder: "Describe the issue or ask for a check...",
        }}
        suggestions={[
          {
            title: "Pipeline Status",
            message: "What's the current pipeline status?",
          },
          {
            title: "Diagnose & Fix",
            message: "Diagnose the issue and fix it. Check the DMS task status, inspect replication instance health, search Datadog logs for errors, and correlate with metrics. Identify the root cause, then take the appropriate remediation action — restart the task, update table mappings, or escalate if the issue is beyond automated repair.",
          },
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
            message: "Create a Datadog monitor that alerts when CDC replication lag exceeds 5 minutes (warning at 3 minutes). Name it 'DMS Sentinel \u2014 CDC Lag Alert' and include a message recommending the operator check DMS task status.",
          },
          {
            title: "Restart & Verify",
            message: "Restart the DMS replication task safely using resume-processing, then wait a moment and verify it's running: check the task status, confirm new Parquet files are landing in S3, and compare source vs target row counts to make sure data is flowing.",
          },
          {
            title: "Instance Capacity Check",
            message: "Check the DMS replication instance health \u2014 status, instance class, allocated storage, free storage, and engine version. Are there any recent events or warnings? Is the instance at risk of running out of storage?",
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

// ===========================================================================
// Dashboard
// ===========================================================================

function Dashboard({ state: rawState }: { state: SentinelState }) {
  const state: SentinelState = rawState ?? {
    pipelineStatus: "unknown",
    lastDiagnosis: null,
    recentActions: [],
  };
  const [now, setNow] = useState<string>("");
  const [theme, setTheme] = useState<"dark" | "light">("dark");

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

  const toggleTheme = useCallback(() => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    // Keep CopilotKit's dark class in sync
    if (next === "dark") {
      document.documentElement.classList.add("dark");
    } else {
      document.documentElement.classList.remove("dark");
    }
  }, [theme]);

  return (
    <div className="min-h-screen p-6 lg:p-10">
      {/* Header */}
      <header className="flex items-center justify-between mb-10">
        <div className="flex items-center gap-4">
          <div
            className="w-10 h-10 rounded-lg border flex items-center justify-center"
            style={{
              backgroundColor: "var(--bg-card)",
              borderColor: "var(--border-subtle)",
            }}
          >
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

        <div className="flex items-center gap-4">
          {/* Theme toggle */}
          <button
            onClick={toggleTheme}
            className="w-9 h-9 rounded-lg border flex items-center justify-center transition-colors"
            style={{
              backgroundColor: "var(--bg-card)",
              borderColor: "var(--border-subtle)",
              color: "var(--toggle-icon-color)",
            }}
            title={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
          >
            {theme === "dark" ? (
              /* Sun icon */
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="5" />
                <line x1="12" y1="1" x2="12" y2="3" />
                <line x1="12" y1="21" x2="12" y2="23" />
                <line x1="4.22" y1="4.22" x2="5.64" y2="5.64" />
                <line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
                <line x1="1" y1="12" x2="3" y2="12" />
                <line x1="21" y1="12" x2="23" y2="12" />
                <line x1="4.22" y1="19.78" x2="5.64" y2="18.36" />
                <line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
              </svg>
            ) : (
              /* Moon icon */
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
              </svg>
            )}
          </button>

          {/* Clock */}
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
        </div>
      </header>

      {/* Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <PipelineStatusCard status={state.pipelineStatus} />
        <DiagnosisCard diagnosis={state.lastDiagnosis} />
        <ActionsCard actions={state.recentActions} />
      </div>

      {/* Pipeline Flow Diagram */}
      <PipelineFlowDiagram status={state.pipelineStatus} />
    </div>
  );
}

// ===========================================================================
// Dashboard Cards
// ===========================================================================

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
    description: "Ask the agent to check status.",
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
            <DashBadge
              label="Severity"
              value={diagnosis.severity.toUpperCase()}
              color={SEVERITY_COLOR[diagnosis.severity]}
            />
            <DashBadge
              label="Confidence"
              value={`${Math.round(diagnosis.confidence * 100)}%`}
              color="var(--blue-accent)"
            />
            <DashBadge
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

function DashBadge({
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

// ===========================================================================
// Pipeline Flow Diagram
// ===========================================================================

function PipelineFlowDiagram({
  status,
}: {
  status: SentinelState["pipelineStatus"];
}) {
  const isHealthy = status === "healthy";
  const isFailed = status === "failed";
  const flowColor = isHealthy
    ? "var(--green-glow)"
    : isFailed
      ? "var(--red-glow)"
      : "var(--blue-accent)";

  return (
    <div
      className="mt-10 pt-6 border-t"
      style={{ borderColor: "var(--border-subtle)" }}
    >
      <div className="flex items-center justify-center gap-0">
        {/* Aurora PostgreSQL */}
        <FlowNode
          label="Aurora PostgreSQL"
          sublabel="Source"
          icon={
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <ellipse cx="12" cy="5" rx="9" ry="3" />
              <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" />
              <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
            </svg>
          }
          color="var(--blue-accent)"
        />

        {/* Arrow 1 */}
        <FlowArrow color={flowColor} active={isHealthy} />

        {/* DMS CDC */}
        <FlowNode
          label="DMS"
          sublabel="CDC Replication"
          icon={
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <polyline points="16 3 21 3 21 8" />
              <line x1="4" y1="20" x2="21" y2="3" />
              <polyline points="21 16 21 21 16 21" />
              <line x1="15" y1="15" x2="21" y2="21" />
              <line x1="4" y1="4" x2="9" y2="9" />
            </svg>
          }
          color={flowColor}
          pulse={isHealthy}
        />

        {/* Arrow 2 */}
        <FlowArrow color={flowColor} active={isHealthy} delay />

        {/* S3 Parquet */}
        <FlowNode
          label="S3 Parquet"
          sublabel="Target"
          icon={
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
            </svg>
          }
          color="var(--green-glow)"
        />
      </div>
    </div>
  );
}

function FlowNode({
  label,
  sublabel,
  icon,
  color,
  pulse = false,
}: {
  label: string;
  sublabel: string;
  icon: React.ReactNode;
  color: string;
  pulse?: boolean;
}) {
  return (
    <div className="flex flex-col items-center gap-1.5 min-w-[100px]">
      <div
        className="w-11 h-11 rounded-lg border flex items-center justify-center"
        style={{
          borderColor: color,
          color: color,
          backgroundColor: "var(--bg-card)",
          boxShadow: pulse ? `0 0 12px ${color}40` : "none",
          transition: "box-shadow 0.3s ease",
        }}
      >
        {icon}
      </div>
      <span
        className="text-[11px] font-semibold"
        style={{ color: "var(--text-primary)", fontFamily: "var(--font-display)" }}
      >
        {label}
      </span>
      <span
        className="text-[10px] uppercase tracking-wider"
        style={{ color: "var(--text-muted)", fontFamily: "var(--font-mono)" }}
      >
        {sublabel}
      </span>
    </div>
  );
}

function FlowArrow({
  color,
  active,
  delay = false,
}: {
  color: string;
  active: boolean;
  delay?: boolean;
}) {
  return (
    <div className="flex items-center mx-2 relative" style={{ width: "60px", height: "20px" }}>
      {/* Static line */}
      <div
        className="absolute top-1/2 left-0 right-0 h-px -translate-y-1/2"
        style={{ backgroundColor: "var(--border-accent)" }}
      />
      {/* Arrowhead */}
      <svg
        className="absolute right-0 -translate-y-1/2 top-1/2"
        width="8"
        height="8"
        viewBox="0 0 8 8"
        fill="none"
      >
        <path d="M1 1L7 4L1 7" stroke={active ? color : "var(--border-accent)"} strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      {/* Animated dot */}
      {active && (
        <div
          className="absolute top-1/2 -translate-y-1/2 w-1.5 h-1.5 rounded-full"
          style={{
            backgroundColor: color,
            boxShadow: `0 0 6px ${color}`,
            animation: `data-particle 2s ease-in-out infinite`,
            animationDelay: delay ? "1s" : "0s",
            left: 0,
          }}
        />
      )}
    </div>
  );
}

// ===========================================================================
// Generative UI — In-Chat Tool Cards
// ===========================================================================

// -- Pipeline Status ----------------------------------------------------------

function PipelineStatusToolCard({
  status,
  result,
}: {
  status: string;
  result: unknown;
}) {
  const isComplete = status === "complete";
  const parsed = isComplete ? safeParse(result) : null;
  const task = (parsed?.task ?? {}) as Record<string, unknown>;
  const taskStatus = (task.status as string) ?? "unknown";
  const stats = (task.replication_task_stats ?? {}) as Record<string, unknown>;

  const statusColor =
    taskStatus === "running"
      ? "var(--green-glow)"
      : taskStatus === "stopped" || taskStatus === "failed"
        ? "var(--red-glow)"
        : "var(--amber-glow)";

  return (
    <ToolCard
      label={isComplete ? "Pipeline Status" : "Checking pipeline..."}
      accentColor={isComplete ? statusColor : "var(--blue-accent)"}
      isRunning={!isComplete}
    >
      {!isComplete ? (
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full animate-pulse" style={{ backgroundColor: "var(--blue-accent)" }} />
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>Querying DMS task...</span>
        </div>
      ) : (
        <div className="space-y-2">
          <p className="text-lg font-bold" style={{ color: statusColor, fontFamily: "var(--font-display)" }}>
            {taskStatus.toUpperCase()}
          </p>
          {typeof task.last_failure_message === "string" && task.last_failure_message && (
            <p className="text-[11px] leading-snug" style={{ color: "var(--red-glow)" }}>
              {task.last_failure_message}
            </p>
          )}
          {stats.FullLoadProgressPercent !== undefined && (
            <div className="flex gap-4 text-[11px]" style={{ color: "var(--text-muted)" }}>
              <span>Load: {String(stats.FullLoadProgressPercent)}%</span>
              {stats.TablesLoaded !== undefined && <span>Tables: {String(stats.TablesLoaded)}</span>}
              {stats.TablesErrored !== undefined && Number(stats.TablesErrored) > 0 && (
                <span style={{ color: "var(--red-glow)" }}>Errors: {String(stats.TablesErrored)}</span>
              )}
            </div>
          )}
        </div>
      )}
    </ToolCard>
  );
}

// -- Compare Source vs Target -------------------------------------------------

function CompareToolCard({
  status,
  result,
}: {
  status: string;
  result: unknown;
}) {
  const isComplete = status === "complete";
  const parsed = isComplete ? safeParse(result) : null;
  const comparisons = (parsed?.comparisons ?? []) as Array<Record<string, unknown>>;

  return (
    <ToolCard
      label={isComplete ? "Source vs Target" : "Comparing data..."}
      accentColor={isComplete ? "var(--blue-accent)" : "var(--blue-accent)"}
      isRunning={!isComplete}
    >
      {!isComplete ? (
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full animate-pulse" style={{ backgroundColor: "var(--blue-accent)" }} />
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>Counting rows in source DB and S3...</span>
        </div>
      ) : comparisons.length === 0 ? (
        <p className="text-xs" style={{ color: "var(--text-muted)" }}>No comparison data.</p>
      ) : (
        <div className="space-y-1.5">
          {/* Table header */}
          <div className="grid grid-cols-4 gap-1 text-[10px] uppercase tracking-wider pb-1"
            style={{ color: "var(--text-muted)", borderBottom: "1px solid var(--border-subtle)" }}>
            <span>Table</span>
            <span className="text-right">Source</span>
            <span className="text-right">Target</span>
            <span className="text-right">Match</span>
          </div>
          {/* Table rows */}
          {comparisons.map((row, i) => {
            const match = row.match;
            const matchColor = match === true
              ? "var(--green-glow)"
              : match === false
                ? "var(--red-glow)"
                : "var(--text-muted)";
            return (
              <div
                key={i}
                className="grid grid-cols-4 gap-1 text-xs py-0.5"
                style={{ color: "var(--text-secondary)" }}
              >
                <span className="truncate">{row.table as string}</span>
                <span className="text-right tabular-nums">
                  {row.source_rows != null ? String(row.source_rows) : "err"}
                </span>
                <span className="text-right tabular-nums">
                  {row.target_rows != null ? String(row.target_rows) : "err"}
                </span>
                <span className="text-right font-semibold" style={{ color: matchColor }}>
                  {match === true ? "OK" : match === false ? "DIFF" : "--"}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </ToolCard>
  );
}

// -- Instance Health ----------------------------------------------------------

function InstanceHealthToolCard({
  status,
  result,
}: {
  status: string;
  result: unknown;
}) {
  const isComplete = status === "complete";
  const parsed = isComplete ? safeParse(result) : null;
  const inst = (parsed?.instance ?? {}) as Record<string, unknown>;
  const events = (parsed?.recent_events ?? []) as Array<Record<string, string>>;

  const instStatus = (inst.status as string) ?? "unknown";
  const statusColor =
    instStatus === "available"
      ? "var(--green-glow)"
      : instStatus === "failed" || instStatus === "incompatible-network"
        ? "var(--red-glow)"
        : "var(--amber-glow)";

  return (
    <ToolCard
      label={isComplete ? "Replication Instance" : "Checking instance..."}
      accentColor={isComplete ? statusColor : "var(--blue-accent)"}
      isRunning={!isComplete}
    >
      {!isComplete ? (
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full animate-pulse" style={{ backgroundColor: "var(--blue-accent)" }} />
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>Querying instance metrics...</span>
        </div>
      ) : (
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <div className="w-2 h-2 rounded-full" style={{ backgroundColor: statusColor }} />
            <span className="text-sm font-bold" style={{ color: statusColor, fontFamily: "var(--font-display)" }}>
              {instStatus.toUpperCase()}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-[11px]" style={{ color: "var(--text-secondary)" }}>
            {typeof inst.instance_class === "string" && inst.instance_class && (
              <>
                <span style={{ color: "var(--text-muted)" }}>Class</span>
                <span>{inst.instance_class}</span>
              </>
            )}
            {typeof inst.engine_version === "string" && inst.engine_version && (
              <>
                <span style={{ color: "var(--text-muted)" }}>Engine</span>
                <span>{inst.engine_version}</span>
              </>
            )}
            {inst.allocated_storage_gb != null && (
              <>
                <span style={{ color: "var(--text-muted)" }}>Storage</span>
                <span>{String(inst.allocated_storage_gb)} GB</span>
              </>
            )}
          </div>
          {events.length > 0 && (
            <div className="pt-1" style={{ borderTop: "1px solid var(--border-subtle)" }}>
              <span className="text-[10px] uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                Recent Events ({events.length})
              </span>
              {events.slice(0, 3).map((ev, i) => (
                <p key={i} className="text-[11px] mt-0.5 leading-snug" style={{ color: "var(--text-secondary)" }}>
                  {ev.message}
                </p>
              ))}
            </div>
          )}
        </div>
      )}
    </ToolCard>
  );
}

// -- Parquet Preview ----------------------------------------------------------

function ParquetPreviewToolCard({
  status,
  result,
}: {
  status: string;
  result: unknown;
}) {
  const isComplete = status === "complete";
  const parsed = isComplete ? safeParse(result) : null;
  const schema = (parsed?.schema ?? []) as Array<Record<string, string>>;
  const rows = (parsed?.sample_rows ?? []) as Array<Record<string, unknown>>;
  const totalRows = parsed?.total_rows as number | undefined;
  const key = parsed?.key as string | undefined;

  const fileName = key?.split("/").pop() ?? key;

  return (
    <ToolCard
      label={isComplete ? "Parquet Preview" : "Reading Parquet..."}
      isRunning={!isComplete}
    >
      {!isComplete ? (
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full animate-pulse" style={{ backgroundColor: "var(--blue-accent)" }} />
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>Downloading and reading file...</span>
        </div>
      ) : (
        <div className="space-y-2">
          {/* File info */}
          <div className="flex items-center justify-between text-[11px]">
            <span className="truncate" style={{ color: "var(--text-secondary)" }}>
              {fileName}
            </span>
            {totalRows != null && (
              <span style={{ color: "var(--text-muted)" }}>
                {totalRows.toLocaleString()} rows
              </span>
            )}
          </div>

          {/* Schema */}
          {schema.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {schema.map((col) => (
                <span
                  key={col.name}
                  className="text-[10px] px-1.5 py-0.5 rounded"
                  style={{
                    backgroundColor: "var(--bg-deep)",
                    border: "1px solid var(--border-subtle)",
                    color: "var(--text-muted)",
                  }}
                >
                  {col.name}
                  <span style={{ color: "var(--blue-accent)" }}> {col.type}</span>
                </span>
              ))}
            </div>
          )}

          {/* Sample rows — compact table */}
          {rows.length > 0 && (
            <div
              className="overflow-x-auto rounded text-[11px]"
              style={{
                backgroundColor: "var(--bg-deep)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <table className="w-full">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                    {Object.keys(rows[0]).map((col) => (
                      <th
                        key={col}
                        className="px-2 py-1 text-left text-[10px] uppercase tracking-wider font-semibold"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.slice(0, 5).map((row, i) => (
                    <tr key={i} style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                      {Object.values(row).map((val, j) => (
                        <td
                          key={j}
                          className="px-2 py-1 truncate max-w-[120px]"
                          style={{ color: "var(--text-secondary)" }}
                        >
                          {val == null ? "null" : String(val)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              {rows.length > 5 && (
                <p className="px-2 py-1 text-[10px]" style={{ color: "var(--text-muted)" }}>
                  +{rows.length - 5} more rows
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </ToolCard>
  );
}

// -- S3 Output ----------------------------------------------------------------

function S3OutputToolCard({
  status,
  result,
}: {
  status: string;
  result: unknown;
}) {
  const isComplete = status === "complete";
  const parsed = isComplete ? safeParse(result) : null;
  const totalObjects = parsed?.total_objects as number | undefined;
  const totalSize = parsed?.total_size_bytes as number | undefined;
  const latest = parsed?.latest_object as Record<string, unknown> | null;
  const recent = (parsed?.recent_objects ?? []) as Array<Record<string, unknown>>;

  function formatBytes(bytes: number): string {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  return (
    <ToolCard
      label={isComplete ? "S3 Delivery" : "Scanning S3..."}
      isRunning={!isComplete}
    >
      {!isComplete ? (
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full animate-pulse" style={{ backgroundColor: "var(--blue-accent)" }} />
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>Listing Parquet files...</span>
        </div>
      ) : (
        <div className="space-y-2">
          {/* Summary metrics */}
          <div className="flex gap-4 text-[11px]">
            <div>
              <span style={{ color: "var(--text-muted)" }}>Files </span>
              <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
                {totalObjects ?? 0}
              </span>
            </div>
            {totalSize != null && (
              <div>
                <span style={{ color: "var(--text-muted)" }}>Size </span>
                <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
                  {formatBytes(totalSize)}
                </span>
              </div>
            )}
          </div>

          {/* Latest file */}
          {latest && (
            <div
              className="text-[11px] rounded px-2 py-1.5"
              style={{
                backgroundColor: "var(--bg-deep)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <div className="flex items-center justify-between">
                <span style={{ color: "var(--text-muted)" }}>Latest</span>
                <span style={{ color: "var(--green-glow)" }}>
                  {String(latest.last_modified).slice(0, 19)}
                </span>
              </div>
              <p className="truncate mt-0.5" style={{ color: "var(--text-secondary)" }}>
                {latest.key as string}
              </p>
            </div>
          )}

          {/* Recent files list */}
          {recent.length > 1 && (
            <div className="text-[11px] space-y-0.5 max-h-24 overflow-y-auto">
              {recent.slice(1, 6).map((obj, i) => (
                <div key={i} className="flex items-center justify-between">
                  <span className="truncate" style={{ color: "var(--text-muted)" }}>
                    {(obj.key as string).split("/").pop()}
                  </span>
                  <span className="tabular-nums shrink-0 ml-2" style={{ color: "var(--text-muted)" }}>
                    {formatBytes(obj.size_bytes as number)}
                  </span>
                </div>
              ))}
              {recent.length > 6 && (
                <p style={{ color: "var(--text-muted)" }}>+{recent.length - 6} more</p>
              )}
            </div>
          )}
        </div>
      )}
    </ToolCard>
  );
}

// -- Datadog Monitor ----------------------------------------------------------

function MonitorToolCard({
  status,
  result,
}: {
  status: string;
  result: unknown;
}) {
  const isComplete = status === "complete";
  const parsed = isComplete ? safeParse(result) : null;
  const action = parsed?.action as string | undefined;
  const monitorId = parsed?.monitor_id;
  const monitorName = parsed?.name as string | undefined;
  const ok = parsed?.status === "ok";

  return (
    <ToolCard
      label={isComplete ? "Datadog Monitor" : "Configuring monitor..."}
      accentColor={isComplete && ok ? "var(--green-glow)" : "var(--blue-accent)"}
      isRunning={!isComplete}
    >
      {!isComplete ? (
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full animate-pulse" style={{ backgroundColor: "var(--blue-accent)" }} />
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>
            {action === "update" ? "Updating" : "Creating"} monitor...
          </span>
        </div>
      ) : (
        <div className="space-y-1.5">
          <div className="flex items-center gap-2">
            {ok ? (
              <svg className="w-4 h-4" style={{ color: "var(--green-glow)" }} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            ) : (
              <svg className="w-4 h-4" style={{ color: "var(--red-glow)" }} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            )}
            <span className="text-xs font-semibold" style={{ color: ok ? "var(--green-glow)" : "var(--red-glow)" }}>
              {ok ? `Monitor ${action}` : "Failed"}
            </span>
          </div>
          {monitorName && (
            <p className="text-[11px]" style={{ color: "var(--text-secondary)" }}>
              {monitorName}
            </p>
          )}
          {monitorId != null && (
            <p className="text-[10px]" style={{ color: "var(--text-muted)" }}>
              ID: {String(monitorId)}
            </p>
          )}
          {!ok && typeof parsed?.message === "string" && (
            <p className="text-[11px]" style={{ color: "var(--red-glow)" }}>
              {parsed.message}
            </p>
          )}
        </div>
      )}
    </ToolCard>
  );
}

// -- Restart Pipeline ---------------------------------------------------------

function RestartToolCard({
  status,
  result,
}: {
  status: string;
  result: unknown;
}) {
  const isComplete = status === "complete";
  const parsed = isComplete ? safeParse(result) : null;
  const ok = parsed?.status === "ok";
  const taskStatus = parsed?.status_after_start as string | undefined;
  const startType = parsed?.effective_start_type as string | undefined;

  return (
    <ToolCard
      label={isComplete ? "Restart Pipeline" : "Restarting..."}
      accentColor={
        !isComplete
          ? "var(--amber-glow)"
          : ok
            ? "var(--green-glow)"
            : "var(--red-glow)"
      }
      isRunning={!isComplete}
    >
      {!isComplete ? (
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full animate-pulse" style={{ backgroundColor: "var(--amber-glow)" }} />
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>Stopping and restarting task...</span>
        </div>
      ) : (
        <div className="space-y-1.5">
          <div className="flex items-center gap-2">
            {ok ? (
              <svg className="w-4 h-4" style={{ color: "var(--green-glow)" }} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
            ) : (
              <svg className="w-4 h-4" style={{ color: "var(--red-glow)" }} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            )}
            <span className="text-xs font-semibold" style={{ color: ok ? "var(--green-glow)" : "var(--red-glow)" }}>
              {ok ? "Task Restarted" : "Restart Failed"}
            </span>
          </div>
          {ok && (
            <div className="text-[11px] space-y-0.5" style={{ color: "var(--text-muted)" }}>
              {taskStatus && <p>Status: <span style={{ color: "var(--text-secondary)" }}>{taskStatus}</span></p>}
              {startType && <p>Mode: <span style={{ color: "var(--text-secondary)" }}>{startType}</span></p>}
            </div>
          )}
          {!ok && typeof parsed?.message === "string" && (
            <p className="text-[11px]" style={{ color: "var(--red-glow)" }}>
              {parsed.message}
            </p>
          )}
        </div>
      )}
    </ToolCard>
  );
}
