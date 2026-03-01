import type { FieldDiff, FieldStatus } from "../../types/reconciliationDashboard";

interface FieldDiffTableProps {
  fields: FieldDiff[];
  overallStatus: FieldStatus;
}

const STATUS_STYLE: Record<FieldStatus, string> = {
  MATCH:    "bg-green-100 text-green-800",
  PARTIAL:  "bg-yellow-100 text-yellow-800",
  MISMATCH: "bg-red-100 text-red-800",
  MISSING:  "bg-gray-100 text-gray-500",
};

export function FieldDiffTable({ fields, overallStatus }: FieldDiffTableProps) {
  if (!fields.length) {
    return <p className="py-4 text-center text-sm text-gray-400">No diff data available</p>;
  }

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      <div className="flex items-center justify-between border-b border-gray-100 px-4 py-2">
        <span className="text-xs font-medium text-gray-500">Field-Level Diff</span>
        <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${STATUS_STYLE[overallStatus]}`}>
          {overallStatus}
        </span>
      </div>
      <table className="w-full text-left text-sm">
        <thead className="bg-gray-50 text-xs font-medium text-gray-500">
          <tr>
            <th className="px-4 py-2">Field</th>
            <th className="px-4 py-2">Bank Value</th>
            <th className="px-4 py-2">Excel Value</th>
            <th className="px-4 py-2 text-center">Status</th>
          </tr>
        </thead>
        <tbody>
          {fields.map((f) => (
            <tr key={f.field_name} className="border-t border-gray-50">
              <td className="px-4 py-2 font-medium text-gray-700">{f.field_name}</td>
              <td className="px-4 py-2 font-mono text-gray-600">{f.bank_value || "—"}</td>
              <td className="px-4 py-2 font-mono text-gray-600">{f.excel_value || "—"}</td>
              <td className="px-4 py-2 text-center">
                <span className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold ${STATUS_STYLE[f.status]}`}>
                  {f.status}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
