import { Check } from "lucide-react";

export type StepState = "done" | "active" | "pending";

const STEPS = [
  { en: "Upload", zh: "上傳" },
  { en: "Import", zh: "匯入" },
  { en: "Reconcile", zh: "對帳" },
];

/** The Upload → Import → Reconcile progress stepper. Each step is done (green
 * check), active (pulsing purple), or pending (gray outline). */
export function ReconcileStepper({ states }: { states: StepState[] }) {
  return (
    <div className="flex items-center text-sm font-medium">
      {STEPS.map((step, i) => {
        const state = states[i] ?? "pending";
        const lineDone = state === "done" && states[i + 1] === "done";
        return (
          <div key={step.en} className="flex items-center">
            <div
              className={`flex items-center gap-1.5 ${
                state === "done"
                  ? "text-green-700"
                  : state === "active"
                    ? "text-[#7B52AE]"
                    : "text-gray-400"
              }`}
            >
              <span
                className={`flex h-5 w-5 items-center justify-center rounded-full ${
                  state === "done" ? "bg-green-600" : "border-2 border-gray-300"
                }`}
              >
                {state === "done" && <Check className="h-3 w-3 text-white" />}
                {state === "active" && (
                  <span className="h-2 w-2 animate-pulse rounded-full bg-[#7B52AE]" />
                )}
              </span>
              <span>
                {step.en} {step.zh}
              </span>
            </div>
            {i < STEPS.length - 1 && (
              <div className={`mx-3 h-px w-10 ${lineDone ? "bg-green-400" : "bg-gray-200"}`} />
            )}
          </div>
        );
      })}
    </div>
  );
}
