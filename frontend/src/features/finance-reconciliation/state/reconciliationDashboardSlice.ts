import { create } from "zustand";
import type {
  DashboardSummary,
  TodoItem,
  ExceptionItem,
  DiffRow,
  AuditLogEntry,
  ExceptionStatus,
  IssueType,
  AuditAction,
} from "../types/reconciliationDashboard";
import * as api from "../services/reconcileApi";

interface ReconciliationDashboardState {
  // ── data ──
  runId: string;
  summary: DashboardSummary | null;
  todos: TodoItem[];
  exceptions: ExceptionItem[];
  exceptionsTotal: number;
  selectedExceptionId: string | null;
  selectedExceptionDetail: ExceptionItem | null;
  diffRow: DiffRow | null;
  auditLogs: AuditLogEntry[];

  // ── filters ──
  statusFilter: ExceptionStatus | "";
  issueTypeFilter: IssueType | "";
  aiFixableFilter: boolean | undefined;

  // ── ui ──
  loading: boolean;
  error: string | null;

  // ── actions ──
  setRunId: (id: string) => void;
  loadDashboard: (runId: string) => Promise<void>;
  loadExceptions: () => Promise<void>;
  selectException: (id: string | null) => Promise<void>;
  loadAuditLogs: (runId: string, exceptionId?: string) => Promise<void>;
  performAction: (exceptionId: string, action: AuditAction, reasoning?: string) => Promise<void>;
  bulkApproveAiFixable: () => Promise<void>;
  setStatusFilter: (v: ExceptionStatus | "") => void;
  setIssueTypeFilter: (v: IssueType | "") => void;
  setAiFixableFilter: (v: boolean | undefined) => void;
}

export const useReconciliationDashboardStore = create<ReconciliationDashboardState>((set, get) => ({
  runId: "f6b2ee45-4788-43f7-93aa-f094616e0050",
  summary: null,
  todos: [],
  exceptions: [],
  exceptionsTotal: 0,
  selectedExceptionId: null,
  selectedExceptionDetail: null,
  diffRow: null,
  auditLogs: [],

  statusFilter: "",
  issueTypeFilter: "",
  aiFixableFilter: undefined,

  loading: false,
  error: null,

  setRunId: (id) => set({ runId: id }),

  loadDashboard: async (runId) => {
    set({ loading: true, error: null, runId, selectedExceptionId: null, selectedExceptionDetail: null, diffRow: null });
    try {
      const [summary, todos, exRes] = await Promise.all([
        api.fetchSummary(runId),
        api.fetchTodos(runId),
        api.fetchExceptions(runId),
      ]);
      set({ summary, todos, exceptions: exRes.items, exceptionsTotal: exRes.total, loading: false });
      // Auto-select first exception
      if (exRes.items.length > 0) {
        get().selectException(exRes.items[0].id);
      }
    } catch (e) {
      set({ loading: false, error: (e as Error).message });
    }
  },

  loadExceptions: async () => {
    const { runId, statusFilter, issueTypeFilter, aiFixableFilter } = get();
    if (!runId) return;
    set({ loading: true, error: null });
    try {
      const res = await api.fetchExceptions(runId, {
        status: statusFilter || undefined,
        issue_type: issueTypeFilter || undefined,
        ai_fixable: aiFixableFilter,
      });
      set({ exceptions: res.items, exceptionsTotal: res.total, loading: false });
    } catch (e) {
      set({ loading: false, error: (e as Error).message });
    }
  },

  selectException: async (id) => {
    if (!id) {
      set({ selectedExceptionId: null, selectedExceptionDetail: null, diffRow: null });
      return;
    }
    set({ selectedExceptionId: id, loading: true, error: null });
    try {
      const [detail, diff] = await Promise.all([
        api.fetchException(id),
        api.fetchDiff(id).catch(() => null),
      ]);
      set({ selectedExceptionDetail: detail, diffRow: diff, loading: false });
    } catch (e) {
      set({ loading: false, error: (e as Error).message });
    }
  },

  loadAuditLogs: async (runId, exceptionId) => {
    try {
      const logs = await api.fetchAuditLogs(runId, exceptionId);
      set({ auditLogs: logs });
    } catch (e) {
      set({ error: (e as Error).message });
    }
  },

  performAction: async (exceptionId, action, reasoning) => {
    set({ loading: true, error: null });
    try {
      await api.performAction(exceptionId, action, "user", reasoning);
      // refresh detail + exceptions + audit logs
      const { runId } = get();
      const [detail, exRes, logs] = await Promise.all([
        api.fetchException(exceptionId),
        api.fetchExceptions(runId),
        api.fetchAuditLogs(runId, exceptionId),
      ]);
      const summary = await api.fetchSummary(runId);
      set({
        selectedExceptionDetail: detail,
        exceptions: exRes.items,
        exceptionsTotal: exRes.total,
        auditLogs: logs,
        summary,
        loading: false,
      });
    } catch (e) {
      set({ loading: false, error: (e as Error).message });
    }
  },

  bulkApproveAiFixable: async () => {
    const { runId, exceptions } = get();
    const ids = exceptions.filter((e) => e.ai_fixable && e.status === "OPEN").map((e) => e.id);
    if (!ids.length) return;
    set({ loading: true, error: null });
    try {
      await api.bulkAction(ids, "APPROVE", "user", "Bulk auto-approve AI-fixable", true);
      // full refresh
      const [summary, exRes, logs] = await Promise.all([
        api.fetchSummary(runId),
        api.fetchExceptions(runId),
        api.fetchAuditLogs(runId),
      ]);
      set({ summary, exceptions: exRes.items, exceptionsTotal: exRes.total, auditLogs: logs, loading: false });
    } catch (e) {
      set({ loading: false, error: (e as Error).message });
    }
  },

  setStatusFilter: (v) => { set({ statusFilter: v }); get().loadExceptions(); },
  setIssueTypeFilter: (v) => { set({ issueTypeFilter: v }); get().loadExceptions(); },
  setAiFixableFilter: (v) => { set({ aiFixableFilter: v }); get().loadExceptions(); },
}));
