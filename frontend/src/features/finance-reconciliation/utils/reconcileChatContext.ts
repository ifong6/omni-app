import { useReconcileSessionStore } from "../state/reconcileSessionStore";

const MAX_EXCEPTIONS = 10;

export interface ReconcileExceptionContext {
  date: string;
  amount: number;
  direction: "in" | "out";
  counterparty_name: string | null;
  reason: string;
}

/** Snapshot of the current reconciliation's exception rows, shaped for the
 * agent-orchestrator `context` field so the agent can create missing docs
 * for them. Returns null when there is no reconciliation result. */
export function getReconcileExceptionsContext(): {
  reconcile_exceptions: ReconcileExceptionContext[];
} | null {
  const result = useReconcileSessionStore.getState().reconciliationResult;
  if (!result) return null;

  const exceptions = result.matches
    .filter((m) => m.category === "awaiting_receipt" || m.category === "no_match")
    .slice(0, MAX_EXCEPTIONS)
    .map((m) => ({
      date: m.date,
      amount: m.amount,
      direction: m.direction,
      counterparty_name: m.counterparty_name ?? null,
      reason: m.reason,
    }));

  if (exceptions.length === 0) return null;
  return { reconcile_exceptions: exceptions };
}
