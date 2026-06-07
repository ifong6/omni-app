import { useEffect, useState } from "react";
import { Bot, Check, Loader2, Circle, AlertCircle } from "lucide-react";
import type { ChatMessage, PipelineStepState } from "../../types";

interface TemplatePipelineProgressBubbleProps {
  message: ChatMessage;
}

function formatElapsed(seconds: number): string {
  if (!seconds || seconds < 1) return "0s";
  if (seconds < 60) return `${seconds}s`;
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return s ? `${m}m ${s}s` : `${m}m`;
}

function StepRow({
  step,
  liveElapsedSec,
}: {
  step: PipelineStepState;
  liveElapsedSec: number | null;
}) {
  const isDone = step.status === "done";
  const isActive = step.status === "active";
  const isFailed = step.status === "failed";

  const displayElapsed =
    isActive && liveElapsedSec !== null ? liveElapsedSec : step.elapsedSec ?? 0;

  return (
    <div className="flex items-center gap-2 py-0.5">
      <span className="flex h-4 w-4 shrink-0 items-center justify-center">
        {isDone && <Check className="h-3.5 w-3.5 text-green-500" />}
        {isActive && (
          <Loader2 className="h-3.5 w-3.5 text-purple-500 animate-spin" />
        )}
        {isFailed && <AlertCircle className="h-3.5 w-3.5 text-red-500" />}
        {!isDone && !isActive && !isFailed && (
          <Circle className="h-3 w-3 text-gray-300" />
        )}
      </span>
      <span
        className={`text-xs flex-1 ${
          isDone
            ? "text-gray-500"
            : isActive
            ? "text-gray-800 font-medium"
            : isFailed
            ? "text-red-600"
            : "text-gray-400"
        }`}
      >
        {step.label}
      </span>
      {(isDone || isActive) && displayElapsed > 0 && (
        <span className="text-[10px] text-gray-400 tabular-nums shrink-0">
          {formatElapsed(displayElapsed)}
        </span>
      )}
    </div>
  );
}

export function TemplatePipelineProgressBubble({
  message,
}: TemplatePipelineProgressBubbleProps) {
  const pipelineState = message.pipelineState;

  // Live ticker for the active step elapsed counter (1s tick).
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!pipelineState || pipelineState.status !== "running") return;
    const id = setInterval(() => setTick((t) => t + 1), 1000);
    return () => clearInterval(id);
  }, [pipelineState?.status]);

  if (!pipelineState) return null;

  const { overallProgress, currentDetail, steps, status, startedAt, error } =
    pipelineState;
  const liveActiveElapsedSec =
    status === "running"
      ? Math.max(0, Math.round((Date.now() - startedAt) / 1000))
      : null;

  // Header label
  let headerLabel = "Creating your template…";
  if (status === "completed") headerLabel = "Template ready";
  if (status === "failed") headerLabel = "Template creation failed";

  // Reference tick to keep linter happy (we read it via Date.now in the calc)
  void tick;

  return (
    <div className="flex items-start gap-2 flex-row">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gray-100 text-gray-600">
        <Bot className="h-4 w-4" />
      </div>

      <div className="max-w-[85%] w-[320px] rounded-xl bg-gray-100 text-gray-800 text-sm leading-relaxed overflow-hidden">
        {/* Header row */}
        <div className="px-3.5 pt-2.5 pb-2 flex items-center justify-between gap-2">
          <span className="font-medium text-gray-800 text-xs">
            {headerLabel}
          </span>
          <span
            className={`text-[11px] tabular-nums ${
              status === "failed" ? "text-red-500" : "text-gray-500"
            }`}
          >
            {Math.min(100, Math.max(0, Math.round(overallProgress)))}%
          </span>
        </div>

        {/* Progress bar */}
        <div className="px-3.5 pb-2">
          <div className="h-1 w-full rounded-full bg-gray-200 overflow-hidden">
            <div
              className={`h-full transition-all duration-500 ${
                status === "failed"
                  ? "bg-red-400"
                  : status === "completed"
                  ? "bg-green-500"
                  : "bg-purple-500"
              }`}
              style={{
                width: `${Math.min(100, Math.max(0, overallProgress))}%`,
              }}
            />
          </div>
        </div>

        {/* Step checklist */}
        <div className="px-3.5 pb-2">
          {steps.map((step) => (
            <StepRow
              key={step.key}
              step={step}
              liveElapsedSec={liveActiveElapsedSec}
            />
          ))}
        </div>

        {/* Current detail line */}
        {currentDetail && (
          <div className="px-3.5 pb-2.5 text-[11px] text-gray-500 leading-snug">
            {currentDetail}
          </div>
        )}

        {/* Error footer */}
        {status === "failed" && error && (
          <div className="px-3.5 pb-2.5 text-[11px] text-red-500 leading-snug">
            {error}
          </div>
        )}
      </div>
    </div>
  );
}
