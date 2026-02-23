import { useState } from "react";
import type { ColumnMapping, SheetRole } from "../../types";

interface ColumnMappingPanelProps {
  headers: string[];
  suggestedMappings: ColumnMapping[];
  role: SheetRole;
  onConfirm: (mappings: ColumnMapping[]) => void;
  onSaveAsTemplate?: (name: string, mappings: ColumnMapping[]) => void;
}

const CANONICAL_OPTIONS = [
  "transaction_date",
  "value_date",
  "posting_date",
  "description",
  "debit_amount",
  "credit_amount",
  "balance",
  "running_balance",
  "reference_number",
  "cheque_number",
  "channel",
  "vendor",
  "gl_code",
  "cost_center",
  "currency",
  "narrative",
  "beneficiary",
  "remittance_info",
  "",
];

export function ColumnMappingPanel({
  headers,
  suggestedMappings,
  role,
  onConfirm,
  onSaveAsTemplate,
}: ColumnMappingPanelProps) {
  const [mappings, setMappings] = useState<ColumnMapping[]>(suggestedMappings);
  const [templateName, setTemplateName] = useState("");

  const updateMapping = (index: number, canonicalKey: string) => {
    setMappings((prev) =>
      prev.map((m, i) =>
        i === index ? { ...m, canonicalKey, confidence: 1.0 } : m,
      ),
    );
  };

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      <div className="flex items-center justify-between border-b border-gray-200 px-4 py-3">
        <div>
          <h3 className="text-sm font-semibold">Column Mapping</h3>
          <p className="text-xs text-gray-400">
            Detected role:{" "}
            <span className="font-medium capitalize">{role}</span>
          </p>
        </div>
        <div className="flex gap-2">
          {onSaveAsTemplate && (
            <div className="flex gap-1">
              <input
                type="text"
                placeholder="Template name"
                value={templateName}
                onChange={(e) => setTemplateName(e.target.value)}
                className="rounded border border-gray-300 px-2 py-1 text-xs"
              />
              <button
                disabled={!templateName}
                onClick={() => onSaveAsTemplate(templateName, mappings)}
                className="rounded bg-gray-100 px-2 py-1 text-xs text-gray-600 hover:bg-gray-200 disabled:opacity-40"
              >
                Save template
              </button>
            </div>
          )}
          <button
            onClick={() => onConfirm(mappings)}
            className="rounded bg-blue-600 px-3 py-1 text-xs font-medium text-white hover:bg-blue-700"
          >
            Confirm
          </button>
        </div>
      </div>

      <table className="w-full text-xs">
        <thead>
          <tr className="bg-gray-50">
            <th className="px-4 py-2 text-left font-medium text-gray-500">#</th>
            <th className="px-4 py-2 text-left font-medium text-gray-500">
              Source Header
            </th>
            <th className="px-4 py-2 text-left font-medium text-gray-500">
              Canonical Key
            </th>
            <th className="px-4 py-2 text-left font-medium text-gray-500">
              Type
            </th>
            <th className="px-4 py-2 text-left font-medium text-gray-500">
              Confidence
            </th>
          </tr>
        </thead>
        <tbody>
          {mappings.map((m, i) => (
            <tr key={i} className="border-t border-gray-100">
              <td className="px-4 py-2 text-gray-400">{m.columnIndex}</td>
              <td className="px-4 py-2 font-medium">{m.sourceHeader}</td>
              <td className="px-4 py-2">
                <select
                  value={m.canonicalKey}
                  onChange={(e) => updateMapping(i, e.target.value)}
                  className="rounded border border-gray-300 px-1 py-0.5 text-xs"
                >
                  {CANONICAL_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>
                      {opt || "(skip)"}
                    </option>
                  ))}
                </select>
              </td>
              <td className="px-4 py-2 text-gray-500">{m.dataType}</td>
              <td className="px-4 py-2">
                <ConfidenceBadge confidence={m.confidence} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ConfidenceBadge({ confidence }: { confidence: number }) {
  const pct = Math.round(confidence * 100);
  const color =
    pct >= 90
      ? "bg-green-100 text-green-700"
      : pct >= 70
        ? "bg-yellow-100 text-yellow-700"
        : "bg-red-100 text-red-700";

  return (
    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${color}`}>
      {pct}%
    </span>
  );
}
