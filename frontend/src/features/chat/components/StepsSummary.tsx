import { useState } from "react";
import { ChevronRight } from "lucide-react";
import type { AgentStep } from "../types/chat";
import { StepIcon } from "./StepIcon";

/** Collapsed "N steps" line above an agent reply; expands to the steps it ran. */
export function StepsSummary({ steps }: { steps: AgentStep[] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mb-1.5">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex items-center gap-1 text-xs text-gray-500 hover:text-gray-700"
      >
        <ChevronRight className={`h-3 w-3 transition-transform ${open ? "rotate-90" : ""}`} />
        {steps.length} {steps.length === 1 ? "step" : "steps"}
      </button>
      {open && (
        <ol className="mt-1 space-y-1 pl-1 text-xs text-gray-500">
          {steps.map((step, i) => (
            <li key={`${i}-${step.label}`} className="flex items-center gap-2">
              <StepIcon icon={step.icon} />
              {step.label}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
