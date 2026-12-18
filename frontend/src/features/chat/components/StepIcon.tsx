import { Eye, Wrench } from "lucide-react";
import type { AgentStep } from "../types/chat";

/** eye = reading, dot = thought, tool = tool call (omni-staged.yaml `step_types`). */
export function StepIcon({ icon }: { icon: AgentStep["icon"] }) {
  if (icon === "eye") return <Eye className="h-3.5 w-3.5 shrink-0 text-gray-500" />;
  if (icon === "tool") return <Wrench className="h-3.5 w-3.5 shrink-0 text-gray-500" />;
  return (
    <span className="flex h-3.5 w-3.5 shrink-0 items-center justify-center">
      <span className="h-1.5 w-1.5 rounded-full bg-gray-400" />
    </span>
  );
}
