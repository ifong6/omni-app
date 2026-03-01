import { create } from "zustand";
import type { ReconcileJob, ReconcilePlan } from "../types";
import { MOCK_JOB, MOCK_PLAN } from "../mocks/reconcile";

interface ReconcileState {
  month: string;
  plan: ReconcilePlan | null;
  job: ReconcileJob | null;
  loading: boolean;
  error: string | null;

  setMonth: (month: string) => void;
  buildPlan: () => void;
  confirmAndRun: () => void;
  reset: () => void;
}

export const useReconcileStore = create<ReconcileState>((set, get) => ({
  month: "2026-01",
  plan: null,
  job: null,
  loading: false,
  error: null,

  setMonth: (month) => set({ month, plan: null, job: null }),

  buildPlan: () => {
    set({ loading: true, error: null });
    // Simulate API call
    setTimeout(() => {
      set({
        plan: { ...MOCK_PLAN, month: get().month },
        loading: false,
      });
    }, 800);
  },

  confirmAndRun: () => {
    set({ loading: true, error: null });
    // Simulate API call
    setTimeout(() => {
      set({
        job: { ...MOCK_JOB, plan: get().plan },
        loading: false,
      });
    }, 1500);
  },

  reset: () => set({ plan: null, job: null, error: null }),
}));
