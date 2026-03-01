import { useState } from "react";
import {
  CheckCircle2,
  XCircle,
  FileText,
  AlertTriangle,
  Sparkles,
} from "lucide-react";
import type { ExceptionItem, DiffRow, AuditAction } from "../../types/reconciliationDashboard";
import { FieldDiffTable } from "./FieldDiffTable";

interface ExceptionDetailProps {
  exception: ExceptionItem;
  diffRow: DiffRow | null;
  loading: boolean;
  onAction: (exceptionId: string, action: AuditAction, reasoning?: string) => void;
}

/** Valid next-actions based on current status. */
const TRANSITIONS: Record<string, AuditAction[]> = {
  OPEN:         ["APPROVE", "REJECT", "REQUEST_DOCS", "ESCALATE"],
  PENDING_DOCS: ["APPROVE", "REJECT", "ESCALATE"],
  IN_TRANSIT:   ["APPROVE", "REJECT", "ESCALATE"],
  ESCALATED:    ["APPROVE", "REJECT"],
};

const ACTION_META: Record<string, { icon: React.ComponentType<{ className?: string }>; color: string }> = {
  APPROVE:      { icon: CheckCircle2,  color: "bg-green-600 hover:bg-green-700" },
  REJECT:       { icon: XCircle,       color: "bg-red-600 hover:bg-red-700" },
  REQUEST_DOCS: { icon: FileText,      color: "bg-blue-600 hover:bg-blue-700" },
  ESCALATE:     { icon: AlertTriangle, color: "bg-orange-600 hover:bg-orange-700" },
};

export function ExceptionDetail({ exception, diffRow, loading, onAction }: ExceptionDetailProps) {
  const [reasoning, setReasoning] = useState("");
  const actions = TRANSITIONS[exception.status] ?? [];

  const handleAction = (action: AuditAction) => {
    onAction(exception.id, action, reasoning || undefined);
    setReasoning("");
  };

  return (
    <div className="flex flex-col gap-4 rounded-lg border border-gray-200 bg-white p-4">
      {/* header */}
      <div className="flex items-start justify-between">
        <div>
          <h3 className="text-sm font-semibold text-gray-900">Exception {exception.id}</h3>
          <p className="mt-0.5 text-xs text-gray-500">{exception.issue_type.replace(/_/g, " ")}</p>
        </div>
        {exception.ai_fixable && (
          <span className="flex items-center gap-1 rounded-full bg-purple-100 px-2 py-0.5 text-[10px] font-semibold text-purple-700">
            <Sparkles className="h-3 w-3" /> AI-Fixable
          </span>
        )}
      </div>

      {/* explanation + suggested action */}
      <div className="space-y-2">
        <InfoRow label="Explanation" value={exception.explanation} />
        <InfoRow label="Suggested Action" value={exception.suggested_action} />
        {exception.transaction && (
          <>
            <InfoRow label="Date" value={exception.transaction.date} />
            <InfoRow
              label="Amount"
              value={exception.transaction.amount?.toLocaleString(undefined, { minimumFractionDigits: 2 }) ?? "—"}
            />
            <InfoRow label="Description" value={exception.transaction.description} />
            <InfoRow label="Source" value={exception.transaction.source} />
          </>
        )}
      </div>

      {/* diff */}
      {diffRow && <FieldDiffTable fields={diffRow.fields} overallStatus={diffRow.overall_status} />}

      {/* action bar */}
      {actions.length > 0 && (
        <div className="space-y-2 border-t border-gray-100 pt-3">
          <textarea
            value={reasoning}
            onChange={(e) => setReasoning(e.target.value)}
            placeholder="Reasoning (optional)"
            className="w-full rounded border border-gray-300 px-3 py-2 text-sm placeholder:text-gray-400 focus:border-blue-500 focus:outline-none"
            rows={2}
          />
          <div className="flex flex-wrap gap-2">
            {actions.map((a) => {
              const meta = ACTION_META[a];
              const Icon = meta?.icon;
              return (
                <button
                  key={a}
                  disabled={loading}
                  onClick={() => handleAction(a)}
                  className={`flex items-center gap-1 rounded px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50 ${meta?.color ?? "bg-gray-600"}`}
                >
                  {Icon && <Icon className="h-3.5 w-3.5" />}
                  {a.replace(/_/g, " ")}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* terminal state notice */}
      {actions.length === 0 && (
        <p className="text-xs text-gray-400 italic">
          This exception is in a terminal state ({exception.status}).
        </p>
      )}
    </div>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  if (!value) return null;
  return (
    <div className="flex gap-2 text-sm">
      <span className="w-28 shrink-0 font-medium text-gray-500">{label}</span>
      <span className="text-gray-700">{value}</span>
    </div>
  );
}
