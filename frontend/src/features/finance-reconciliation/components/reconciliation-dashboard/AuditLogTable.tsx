import { Clock } from "lucide-react";
import type { AuditLogEntry } from "../../types/reconciliationDashboard";

interface AuditLogTableProps {
  logs: AuditLogEntry[];
}

export function AuditLogTable({ logs }: AuditLogTableProps) {
  if (!logs.length) {
    return (
      <div className="rounded-lg border border-gray-200 bg-white px-4 py-6 text-center text-sm text-gray-400">
        No audit log entries yet
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      <div className="flex items-center gap-2 border-b border-gray-100 px-4 py-2">
        <Clock className="h-4 w-4 text-gray-400" />
        <span className="text-xs font-medium text-gray-500">Audit Trail</span>
        <span className="ml-auto text-[10px] text-gray-400">{logs.length} entries</span>
      </div>
      <div className="overflow-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-gray-50 text-xs font-medium text-gray-500">
            <tr>
              <th className="px-4 py-2">Time</th>
              <th className="px-4 py-2">Action</th>
              <th className="px-4 py-2">Transition</th>
              <th className="px-4 py-2">By</th>
              <th className="px-4 py-2">Reasoning</th>
            </tr>
          </thead>
          <tbody>
            {logs.map((log) => (
              <tr key={log.id} className="border-t border-gray-50">
                <td className="whitespace-nowrap px-4 py-2 text-xs text-gray-500">
                  {formatTime(log.performed_at)}
                </td>
                <td className="px-4 py-2 font-medium text-gray-700">
                  {log.action.replace(/_/g, " ")}
                </td>
                <td className="px-4 py-2 text-xs text-gray-500">
                  {log.from_status && log.to_status
                    ? `${log.from_status} → ${log.to_status}`
                    : "—"}
                </td>
                <td className="px-4 py-2 text-gray-600">{log.performed_by || "—"}</td>
                <td className="max-w-[220px] truncate px-4 py-2 text-gray-500">
                  {log.reasoning || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function formatTime(iso: string): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}
