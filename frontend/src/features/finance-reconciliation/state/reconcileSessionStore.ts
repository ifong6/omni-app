import { create } from "zustand";
import type { BankStatementExtraction } from "../types/statementExtraction";
import type { ReconciliationResult } from "../types/reconciliationResult";

/** The single source of truth for where the reconcile flow is. The rendered
 * page/route is derived entirely from this — see ReconcileFlowLayout's guard. */
export type ReconcileStage =
  | "empty" // nothing uploaded — upload page (drop zone)
  | "parsing" // file dropped, statement being parsed — workspace loading view
  | "imported" // parsed, awaiting reconcile confirmation — workspace Step-1 table
  | "reconciling" // reconcile confirmed, transcript animating — workspace skeleton board
  | "reconciled" // result ready — workspace Step-3 board
  | "error"; // parse failed — back to upload page

interface ReconcileSessionState {
  stage: ReconcileStage;
  activeFile: File | null;
  /** The exact File object `extraction` was parsed from — compared by reference
   * so a panel remount with the same file restores instead of re-parsing. */
  parsedFile: File | null;
  extraction: BankStatementExtraction | null;
  reconciliationResult: ReconciliationResult | null;
  setStage: (stage: ReconcileStage) => void;
  setActiveFile: (file: File | null) => void;
  setParsedFile: (file: File | null) => void;
  setExtraction: (extraction: BankStatementExtraction | null) => void;
  setReconciliationResult: (result: ReconciliationResult | null) => void;
  clearSession: () => void;
}

export const useReconcileSessionStore = create<ReconcileSessionState>((set) => ({
  stage: "empty",
  activeFile: null,
  parsedFile: null,
  extraction: null,
  reconciliationResult: null,
  setStage: (stage) => set({ stage }),
  setActiveFile: (activeFile) => set({ activeFile }),
  setParsedFile: (parsedFile) => set({ parsedFile }),
  setExtraction: (extraction) => set({ extraction }),
  setReconciliationResult: (reconciliationResult) => set({ reconciliationResult }),
  clearSession: () =>
    set({
      stage: "empty",
      activeFile: null,
      parsedFile: null,
      extraction: null,
      reconciliationResult: null,
    }),
}));

/** The URL a given stage must be on. */
export function canonicalPathForStage(stage: ReconcileStage): string {
  return stage === "empty" || stage === "error"
    ? "/finance/reconcile/upload"
    : "/finance/reconcile/workspace";
}
