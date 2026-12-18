import { create } from "zustand";

/**
 * Tracks the finance entity the user is currently viewing (a job and/or a
 * specific quotation) so the chat agent can act on it without the user typing
 * the identifier. Set by JobDetail / the quotation preview; sent with each
 * chat request as `context`.
 */
interface FinanceContextState {
  activeJobNo: string | null;
  activeQuoNo: string | null;
  setContext: (ctx: { activeJobNo?: string | null; activeQuoNo?: string | null }) => void;
  clearContext: () => void;
}

export const useFinanceContextStore = create<FinanceContextState>((set) => ({
  activeJobNo: null,
  activeQuoNo: null,
  setContext: (ctx) =>
    set((prev) => ({
      activeJobNo: ctx.activeJobNo !== undefined ? ctx.activeJobNo : prev.activeJobNo,
      activeQuoNo: ctx.activeQuoNo !== undefined ? ctx.activeQuoNo : prev.activeQuoNo,
    })),
  clearContext: () => set({ activeJobNo: null, activeQuoNo: null }),
}));

/**
 * Snapshot shaped for the agent-orchestrator request body. Returns null when
 * nothing is active so we don't send an empty object.
 */
export const getActiveFinanceContext = (): {
  active_job_no: string;
  active_quo_no: string;
} | null => {
  const { activeJobNo, activeQuoNo } = useFinanceContextStore.getState();
  if (!activeJobNo && !activeQuoNo) return null;
  return {
    active_job_no: activeJobNo || "",
    active_quo_no: activeQuoNo || "",
  };
};
