import type { ReconcileJob, MatchResult, MatchType } from "../../types";

interface ReconcileFindingsProps {
  job: ReconcileJob;
}

export function ReconcileFindings({ job }: ReconcileFindingsProps) {
  const { summary, findings } = job;

  return (
    <div className="space-y-4">
      {/* Summary */}
      {summary && (
        <div className="grid grid-cols-4 gap-3">
          <SummaryCard
            label="Exact Matches"
            count={summary.exactMatches}
            color="bg-green-50 text-green-700 border-green-200"
          />
          <SummaryCard
            label="Fuzzy Matches"
            count={summary.fuzzyMatches}
            color="bg-yellow-50 text-yellow-700 border-yellow-200"
          />
          <SummaryCard
            label="Bankbook Only"
            count={summary.bankbookOnly}
            color="bg-red-50 text-red-700 border-red-200"
          />
          <SummaryCard
            label="Statement Only"
            count={summary.statementOnly}
            color="bg-orange-50 text-orange-700 border-orange-200"
          />
        </div>
      )}

      {/* Findings table */}
      <div className="rounded-lg border border-gray-200 bg-white">
        <div className="border-b border-gray-200 px-4 py-3">
          <h3 className="text-sm font-semibold">
            Findings ({findings.length})
          </h3>
        </div>
        <div className="overflow-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-gray-50">
                <th className="px-4 py-2 text-left font-medium text-gray-500">
                  Type
                </th>
                <th className="px-4 py-2 text-left font-medium text-gray-500">
                  Bankbook Row
                </th>
                <th className="px-4 py-2 text-left font-medium text-gray-500">
                  Statement Row
                </th>
                <th className="px-4 py-2 text-left font-medium text-gray-500">
                  Confidence
                </th>
                <th className="px-4 py-2 text-left font-medium text-gray-500">
                  Matched Fields
                </th>
                <th className="px-4 py-2 text-left font-medium text-gray-500">
                  Citations
                </th>
              </tr>
            </thead>
            <tbody>
              {findings.map((f, i) => (
                <FindingRow key={i} result={f} />
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function SummaryCard({
  label,
  count,
  color,
}: {
  label: string;
  count: number;
  color: string;
}) {
  return (
    <div className={`rounded-lg border p-3 ${color}`}>
      <p className="text-2xl font-bold">{count}</p>
      <p className="text-xs">{label}</p>
    </div>
  );
}

function FindingRow({ result }: { result: MatchResult }) {
  const bbDesc = result.bankbookRow
    ? String(result.bankbookRow.description ?? "")
    : "\u2014";
  const stDesc = result.statementRow
    ? String(result.statementRow.description ?? "")
    : "\u2014";

  return (
    <tr className="border-t border-gray-100 hover:bg-gray-50/50">
      <td className="px-4 py-2">
        <MatchTypeBadge type={result.matchType} />
      </td>
      <td className="max-w-[160px] truncate px-4 py-2" title={bbDesc}>
        {bbDesc}
      </td>
      <td className="max-w-[160px] truncate px-4 py-2" title={stDesc}>
        {stDesc}
      </td>
      <td className="px-4 py-2">
        {result.confidence > 0
          ? `${Math.round(result.confidence * 100)}%`
          : "\u2014"}
      </td>
      <td className="px-4 py-2 text-gray-500">
        {result.matchedFields.join(", ") || "\u2014"}
      </td>
      <td className="px-4 py-2">
        {result.citations.map((c, i) => (
          <span key={i} className="mr-1 text-gray-400">
            {c.fileName}:{c.rowIndexes.join(",")}
          </span>
        ))}
      </td>
    </tr>
  );
}

const MATCH_TYPE_COLORS: Record<MatchType, string> = {
  exact: "bg-green-100 text-green-700",
  fuzzy: "bg-yellow-100 text-yellow-700",
  bankbook_only: "bg-red-100 text-red-700",
  statement_only: "bg-orange-100 text-orange-700",
};

function MatchTypeBadge({ type }: { type: MatchType }) {
  return (
    <span
      className={`rounded-full px-2 py-0.5 text-xs font-medium ${MATCH_TYPE_COLORS[type]}`}
    >
      {type.replace("_", " ")}
    </span>
  );
}
