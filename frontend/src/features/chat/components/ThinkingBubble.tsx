import { Bot, Loader2 } from "lucide-react";
import type { AgentStep } from "../types/chat";
import { StepIcon } from "./StepIcon";

interface ThinkingBubbleProps {
  /** Streamed progress labels for the in-flight request; the last one is the current step. */
  steps?: AgentStep[];
}

/** Shown while the agent works: live progress steps when the backend streams them,
 * otherwise the classic three-dot indicator. */
export function ThinkingBubble({ steps = [] }: ThinkingBubbleProps) {
  return (
    <div className="flex items-start gap-2">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gray-100 text-gray-600">
        <Bot className="h-4 w-4" />
      </div>

      <div className="rounded-xl bg-gray-100 px-3.5 py-2.5">
        {steps.length > 0 ? (
          <ol className="space-y-1.5 text-sm" aria-live="polite">
            {steps.map((step, i) => {
              const current = i === steps.length - 1;
              return (
                <li
                  key={`${i}-${step.label}`}
                  className={`flex items-center gap-2 ${current ? "text-gray-800" : "text-gray-500"}`}
                >
                  {current ? (
                    <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[#7B52AE]" />
                  ) : (
                    <StepIcon icon={step.icon} />
                  )}
                  <span>{step.label}</span>
                </li>
              );
            })}
          </ol>
        ) : (
          <div className="flex items-center gap-1">
            <span className="h-1.5 w-1.5 rounded-full bg-gray-400 animate-[pulse-dot_1.4s_ease-in-out_infinite]" />
            <span className="h-1.5 w-1.5 rounded-full bg-gray-400 animate-[pulse-dot_1.4s_ease-in-out_0.2s_infinite]" />
            <span className="h-1.5 w-1.5 rounded-full bg-gray-400 animate-[pulse-dot_1.4s_ease-in-out_0.4s_infinite]" />
          </div>
        )}
        <style>{`
          @keyframes pulse-dot {
            0%, 80%, 100% { opacity: 0.3; transform: scale(1); }
            40% { opacity: 1; transform: scale(1.3); }
          }
        `}</style>
      </div>
    </div>
  );
}
