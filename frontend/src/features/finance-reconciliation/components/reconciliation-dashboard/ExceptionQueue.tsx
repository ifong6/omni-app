import { Sparkles, Filter } from "lucide-react";
import type {
  ExceptionItem,
  ExceptionStatus,
  IssueType,
} from "../../types/reconciliationDashboard";

interface ExceptionQueueProps {
  exceptions: ExceptionItem[];
  total: number;
  selectedId: string | null;
  statusFilter: ExceptionStatus | "";
  issueTypeFilter: IssueType | "";
  aiFixableFilter: boolean | undefined;
  loading: boolean;
  onSelect: (id: string) => void;
  onStatusFilter: (v: ExceptionStatus | "") => void;
  onIssueTypeFilter: (v: IssueType | "") => void;
  onAiFixableFilter: (v: boolean | undefined) => void;
  onBulkApprove: () => void;
}

const STATUS_OPTIONS: ExceptionStatus[] = [
  "OPEN", "APPROVED", "REJECTED", "PENDING_DOCS", "IN_TRANSIT", "ESCALATED",
];

const ISSUE_OPTIONS: IssueType[] = [
  "FEE_OR_ROUNDING", "DELAYED_ENTRY", "MISSING_IN_EXCEL",
  "MISSING_IN_BANK", "DUPLICATE_RECORD", "DESCRIPTION_MISMATCH",
];

export function ExceptionQueue({
  exceptions,
  total,
  selectedId,
  statusFilter,
  issueTypeFilter,
  aiFixableFilter,
  loading,
  onSelect,
  onStatusFilter,
  onIssueTypeFilter,
  onAiFixableFilter,
  onBulkApprove,
}: ExceptionQueueProps) {
  return (
    <div className="flex h-full flex-col rounded-lg border border-gray-200 bg-white">
      {/* toolbar */}
      <div className="flex flex-wrap items-center gap-2 border-b border-gray-100 px-4 py-3">
        <Filter className="h-4 w-4 text-gray-400" />

        <select
          className="rounded border border-gray-300 px-2 py-1 text-xs"
          value={statusFilter}
          onChange={(e) => onStatusFilter(e.target.value as ExceptionStatus | "")}
        >
          <option value="">All Status</option>
          {STATUS_OPTIONS.map((s) => (
            <option key={s} value={s}>{formatLabel(s)}</option>
          ))}
        </select>

        <select
          className="rounded border border-gray-300 px-2 py-1 text-xs"
          value={issueTypeFilter}
          onChange={(e) => onIssueTypeFilter(e.target.value as IssueType | "")}
        >
          <option value="">All Types</option>
          {ISSUE_OPTIONS.map((t) => (
            <option key={t} value={t}>{formatLabel(t)}</option>
          ))}
        </select>

        <label className="ml-1 flex items-center gap-1 text-xs text-gray-600">
          <input
            type="checkbox"
            className="rounded"
            checked={aiFixableFilter === true}
            onChange={(e) => onAiFixableFilter(e.target.checked ? true : undefined)}
          />
          AI-Fixable
        </label>

        <button
          onClick={onBulkApprove}
          disabled={loading}
          className="ml-auto flex items-center gap-1 rounded bg-purple-600 px-3 py-1 text-xs font-medium text-white hover:bg-purple-700 disabled:opacity-50"
        >
          <Sparkles className="h-3 w-3" />
          Bulk Approve AI
        </button>
      </div>

      {/* table */}
      <div className="flex-1 overflow-auto">
        <table className="w-full text-left text-sm">
          <thead className="sticky top-0 bg-gray-50 text-xs font-medium text-gray-500">
            <tr>
              <th className="px-4 py-2">Status</th>
              <th className="px-4 py-2">Type</th>
              <th className="px-4 py-2">Date</th>
              <th className="px-4 py-2 text-right">Amount</th>
              <th className="px-4 py-2 text-center">AI</th>
              <th className="px-4 py-2">Description</th>
            </tr>
          </thead>
          <tbody>
            {exceptions.map((ex) => (
              <tr
                key={ex.id}
                onClick={() => onSelect(ex.id)}
                className={`cursor-pointer border-b border-gray-50 hover:bg-blue-50/50 ${
                  selectedId === ex.id ? "bg-blue-50" : ""
                }`}
              >
                <td className="px-4 py-2">
                  <StatusBadge status={ex.status} />
                </td>
                <td className="px-4 py-2">
                  <IssueTypeBadge type={ex.issue_type} />
                </td>
                <td className="whitespace-nowrap px-4 py-2 text-gray-600">
                  {ex.transaction?.date ?? "—"}
                </td>
                <td className="whitespace-nowrap px-4 py-2 text-right font-mono text-gray-700">
                  {ex.transaction?.amount != null
                    ? ex.transaction.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })
                    : "—"}
                </td>
                <td className="px-4 py-2 text-center">
                  {ex.ai_fixable && <Sparkles className="mx-auto h-3.5 w-3.5 text-purple-500" />}
                </td>
                <td className="max-w-[200px] truncate px-4 py-2 text-gray-600">
                  {ex.explanation}
                </td>
              </tr>
            ))}
            {exceptions.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-sm text-gray-400">
                  {loading ? "Loading..." : "No exceptions found"}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* footer */}
      <div className="border-t border-gray-100 px-4 py-2 text-xs text-gray-400">
        Showing {exceptions.length} of {total}
      </div>
    </div>
  );
}

// ── badge helpers ──

const STATUS_COLORS: Record<string, string> = {
  OPEN:         "bg-yellow-100 text-yellow-800",
  APPROVED:     "bg-green-100 text-green-800",
  REJECTED:     "bg-red-100 text-red-800",
  PENDING_DOCS: "bg-blue-100 text-blue-800",
  IN_TRANSIT:   "bg-cyan-100 text-cyan-800",
  ESCALATED:    "bg-orange-100 text-orange-800",
};

function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold ${STATUS_COLORS[status] ?? "bg-gray-100 text-gray-600"}`}>
      {formatLabel(status)}
    </span>
  );
}

const ISSUE_COLORS: Record<string, string> = {
  FEE_OR_ROUNDING:       "bg-amber-100 text-amber-800",
  DELAYED_ENTRY:         "bg-sky-100 text-sky-800",
  MISSING_IN_EXCEL:      "bg-rose-100 text-rose-800",
  MISSING_IN_BANK:       "bg-pink-100 text-pink-800",
  DUPLICATE_RECORD:      "bg-violet-100 text-violet-800",
  DESCRIPTION_MISMATCH:  "bg-teal-100 text-teal-800",
};

function IssueTypeBadge({ type }: { type: string }) {
  return (
    <span className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold ${ISSUE_COLORS[type] ?? "bg-gray-100 text-gray-600"}`}>
      {formatLabel(type)}
    </span>
  );
}

function formatLabel(s: string) {
  return s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}
