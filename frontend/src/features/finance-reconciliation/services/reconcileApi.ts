import { apiConfig } from "../../../config/api.config";
import type {
  DashboardSummary,
  TodoItem,
  AuditLogEntry,
  AuditLogListResponse,
  ExceptionItem,
  ExceptionListResponse,
  ExceptionFilters,
  DiffRow,
  ActionResponse,
  AuditAction,
  BulkActionResult,
} from "../types/reconciliationDashboard";
import type { BankStatementExtraction } from "../types/statementExtraction";
import type { ReconciliationResult } from "../types/reconciliationResult";

const BASE = `${apiConfig.backend.baseURL}/agent/reconciliation`;

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  return res.json() as Promise<T>;
}

function qs(params: Record<string, string | number | boolean | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

// ─── Read endpoints ──────────────────────────────────────

export async function parseStatement(file: File): Promise<BankStatementExtraction> {
  const formData = new FormData();
  formData.append("file", file);

  // Not using the shared `request()` helper — it hardcodes a JSON Content-Type,
  // which would break the multipart boundary the browser needs to set itself.
  const res = await fetch(`${BASE}/parse-statement`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  return res.json() as Promise<BankStatementExtraction>;
}

export function reconcileStatement(
  extraction: BankStatementExtraction
): Promise<ReconciliationResult> {
  return request(`${BASE}/reconcile`, {
    method: "POST",
    body: JSON.stringify(extraction),
  });
}

export function fetchSummary(runId: string): Promise<DashboardSummary> {
  return request(`${BASE}/summary${qs({ run_id: runId })}`);
}

export function fetchTodos(runId: string, limit = 10): Promise<TodoItem[]> {
  return request(`${BASE}/todos${qs({ run_id: runId, limit })}`);
}

export function fetchAuditLogs(
  runId: string,
  exceptionId?: string,
  limit = 50,
  offset = 0,
): Promise<AuditLogEntry[]> {
  return request<AuditLogListResponse>(
    `${BASE}/audit-logs${qs({ run_id: runId, exception_id: exceptionId, limit, offset })}`,
  ).then((r) => r.items);
}

export function fetchExceptions(
  runId: string,
  filters?: ExceptionFilters,
): Promise<ExceptionListResponse> {
  return request(
    `${BASE}/exceptions${qs({ run_id: runId, ...filters })}`,
  );
}

export function fetchException(exceptionId: string): Promise<ExceptionItem> {
  return request(`${BASE}/exceptions/${encodeURIComponent(exceptionId)}`);
}

export function fetchDiff(exceptionId: string): Promise<DiffRow> {
  return request(`${BASE}/exceptions/${encodeURIComponent(exceptionId)}/diff`);
}

// ─── Action endpoints ────────────────────────────────────

export function performAction(
  exceptionId: string,
  action: AuditAction,
  performedBy: string,
  reasoning?: string,
): Promise<ActionResponse> {
  return request(`${BASE}/exceptions/${encodeURIComponent(exceptionId)}/action`, {
    method: "POST",
    body: JSON.stringify({ action, performed_by: performedBy, reasoning }),
  });
}

export function bulkAction(
  ids: string[],
  action: AuditAction,
  performedBy: string,
  reasoning?: string,
  aiFixableOnly?: boolean,
): Promise<BulkActionResult[]> {
  return request<{ results: BulkActionResult[] }>(`${BASE}/exceptions/bulk-actions`, {
    method: "POST",
    body: JSON.stringify({
      exception_ids: ids,
      action,
      performed_by: performedBy,
      reasoning,
      ai_fixable_only: aiFixableOnly,
    }),
  }).then((r) => r.results);
}
