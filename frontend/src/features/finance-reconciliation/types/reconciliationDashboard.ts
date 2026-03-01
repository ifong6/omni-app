/* ── Reconciliation Dashboard types ── */

// ─── Enums ───────────────────────────────────────────────

export type ExceptionStatus =
  | "OPEN"
  | "APPROVED"
  | "REJECTED"
  | "PENDING_DOCS"
  | "IN_TRANSIT"
  | "ESCALATED";

export type IssueType =
  | "FEE_OR_ROUNDING"
  | "DELAYED_ENTRY"
  | "MISSING_IN_EXCEL"
  | "MISSING_IN_BANK"
  | "DUPLICATE_RECORD"
  | "DESCRIPTION_MISMATCH";

export type AuditAction =
  | "CONFIRM"
  | "CREATE_RULE"
  | "ASSIGN"
  | "APPROVE"
  | "REJECT"
  | "REQUEST_DOCS"
  | "ESCALATE";

export type FieldStatus = "MATCH" | "PARTIAL" | "MISMATCH" | "MISSING";

// ─── GET /summary ────────────────────────────────────────

export interface DashboardSummary {
  run_id: string;
  total_records: number;
  matched_count: number;
  amount_diff_count: number;
  unmatched_count: number;
  match_rate: number;
  total_exceptions: number;
  open_exceptions: number;
  resolved_exceptions: number;
  resolution_rate: number;
  ai_fixable_count: number;
  issue_breakdown: Record<string, number>;
}

// ─── GET /todos ──────────────────────────────────────────

export interface TodoItem {
  exception_id: string;
  issue_type: IssueType;
  description: string;
  ai_fixable: boolean;
  transaction_date: string;
  transaction_amount: number;
}

// ─── GET /exceptions (list) ──────────────────────────────

export interface ExceptionTransaction {
  date: string;
  amount: number;
  description: string;
  source: string;
}

export interface ExceptionItem {
  id: string;
  status: ExceptionStatus;
  ai_fixable: boolean;
  issue_type: IssueType;
  explanation: string;
  suggested_action: string;
  audit_action: string;
  audit_reasoning: string;
  audited_by: string;
  audited_at: string;
  match_result_id: string;
  transaction: ExceptionTransaction;
}

export interface ExceptionListResponse {
  items: ExceptionItem[];
  total: number;
}

// ─── GET /exceptions/:id/diff ────────────────────────────

export interface FieldDiff {
  field_name: string;
  bank_value: string;
  excel_value: string;
  status: FieldStatus;
  note: string;
}

export interface DiffRow {
  exception_id: string;
  match_result_id: string;
  fields: FieldDiff[];
  overall_status: FieldStatus;
}

// ─── GET /audit-logs ─────────────────────────────────────

export interface AuditLogEntry {
  id: string;
  exception_id: string;
  action: string;
  from_status: string;
  to_status: string;
  performed_by: string;
  performed_at: string;
  reasoning: string;
  metadata: Record<string, unknown>;
}

export interface AuditLogListResponse {
  items: AuditLogEntry[];
}

// ─── POST /exceptions/:id/action ─────────────────────────

export interface ActionRequest {
  action: AuditAction;
  performed_by: string;
  reasoning?: string;
}

export interface ActionResponse {
  exception_id: string;
  new_status: ExceptionStatus;
  action: string;
}

// ─── POST /exceptions/bulk-actions ───────────────────────

export interface BulkActionRequest {
  exception_ids: string[];
  action: AuditAction;
  performed_by: string;
  reasoning?: string;
  ai_fixable_only?: boolean;
}

export interface BulkActionResult {
  exception_id: string;
  new_status: ExceptionStatus;
  action: string;
  error?: string;
}

export interface BulkActionResponse {
  results: BulkActionResult[];
}

// ─── Filter helpers ──────────────────────────────────────

export interface ExceptionFilters {
  status?: ExceptionStatus;
  issue_type?: IssueType;
  ai_fixable?: boolean;
  sort_by?: string;
  sort_dir?: "asc" | "desc";
  limit?: number;
  offset?: number;
}
