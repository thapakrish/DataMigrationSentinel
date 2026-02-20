import { CatchAllActionRenderProps } from "@copilotkit/react-core";
import { useState } from "react";

export type BackendToolsProps = CatchAllActionRenderProps & {
  themeColor: string;
};

const TOOL_LABELS: Record<string, string> = {
  get_pipeline_status: "PIPELINE STATUS",
  update_table_mappings: "UPDATE MAPPINGS",
  restart_pipeline: "RESTART PIPELINE",
  check_s3_output: "S3 DELIVERY",
  compare_pipeline_data: "SOURCE vs TARGET",
  check_instance_health: "INSTANCE HEALTH",
  preview_parquet: "PARQUET PREVIEW",
  manage_monitor: "DATADOG MONITOR",
};

export function DefaultToolComponent({
  name,
  args,
  status,
  result,
}: BackendToolsProps) {
  const [showArgs, setShowArgs] = useState(false);
  const [showResult, setShowResult] = useState(false);
  const isRunning = status === "executing" || status === "inProgress";
  const isComplete = status === "complete";
  const label = TOOL_LABELS[name] || name.replace(/_/g, " ").toUpperCase();

  return (
    <div
      className="rounded-lg my-3 max-w-sm w-full overflow-hidden"
      style={{
        backgroundColor: "var(--bg-card)",
        border: `1px solid ${isRunning ? "var(--blue-accent)" : "var(--border-subtle)"}`,
        fontFamily: "var(--font-mono)",
        transition: "border-color 0.3s ease",
      }}
    >
      {/* Header bar */}
      <div
        className="flex items-center justify-between px-3 py-2"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
        <div className="flex items-center gap-2">
          {isRunning ? (
            <div
              className="w-2 h-2 rounded-full animate-pulse"
              style={{ backgroundColor: "var(--blue-accent)" }}
            />
          ) : isComplete ? (
            <div
              className="w-2 h-2 rounded-full"
              style={{ backgroundColor: "var(--green-glow)" }}
            />
          ) : (
            <div
              className="w-2 h-2 rounded-full"
              style={{ backgroundColor: "var(--text-muted)" }}
            />
          )}
          <span
            className="text-[10px] font-semibold tracking-widest uppercase"
            style={{ color: "var(--text-secondary)" }}
          >
            {label}
          </span>
        </div>
        <span
          className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded"
          style={{
            color: isRunning
              ? "var(--blue-accent)"
              : isComplete
                ? "var(--green-glow)"
                : "var(--text-muted)",
            backgroundColor: isRunning
              ? "rgba(59, 130, 246, 0.1)"
              : isComplete
                ? "rgba(34, 197, 94, 0.1)"
                : "transparent",
          }}
        >
          {isRunning ? "running" : status}
        </span>
      </div>

      {/* Body */}
      <div className="px-3 py-2 space-y-2">
        {/* Arguments toggle */}
        {args && Object.keys(args).length > 0 && (
          <div>
            <button
              onClick={() => setShowArgs(!showArgs)}
              className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider mb-1"
              style={{ color: "var(--text-muted)" }}
            >
              <svg
                className={`w-2.5 h-2.5 transition-transform ${showArgs ? "rotate-90" : ""}`}
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M9 5l7 7-7 7"
                />
              </svg>
              args
            </button>
            {showArgs && (
              <div
                className="rounded p-2 space-y-0.5 text-xs"
                style={{
                  backgroundColor: "var(--bg-deep)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                {Object.entries(args).map(([key, value]) => (
                  <div key={key} className="flex gap-2">
                    <span style={{ color: "var(--text-muted)" }}>{key}:</span>
                    <span
                      className="font-mono truncate"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      {typeof value === "string"
                        ? value.length > 60
                          ? value.slice(0, 60) + "..."
                          : value
                        : JSON.stringify(value)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Result toggle */}
        {result && (
          <div>
            <button
              onClick={() => setShowResult(!showResult)}
              className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider mb-1"
              style={{ color: "var(--text-muted)" }}
            >
              <svg
                className={`w-2.5 h-2.5 transition-transform ${showResult ? "rotate-90" : ""}`}
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M9 5l7 7-7 7"
                />
              </svg>
              result
            </button>
            {showResult && (
              <div
                className="rounded p-2"
                style={{
                  backgroundColor: "var(--bg-deep)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <pre
                  className="text-xs font-mono whitespace-pre-wrap break-words max-h-48 overflow-y-auto"
                  style={{ color: "var(--text-secondary)" }}
                >
                  {typeof result === "string"
                    ? result
                    : JSON.stringify(result, null, 2)}
                </pre>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
