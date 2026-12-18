import { useMemo, useState } from "react";
import type { MatchCategory, ReconciliationResult, TransactionMatch } from "../../types/reconciliationResult";

interface ReconciledBoardProps {
  result: ReconciliationResult;
}

const STATUS_BADGE: Record<MatchCategory, { label: string; dot: string; text: string }> = {
  matched_invoice: { label: "Matched", dot: "bg-green-500", text: "text-green-700" },
  matched_batch: { label: "Matched", dot: "bg-green-500", text: "text-green-700" },
  internal_transfer: { label: "No doc", dot: "bg-gray-400", text: "text-gray-600" },
  awaiting_receipt: { label: "Human Review", dot: "bg-amber-500", text: "text-amber-700" },
  no_match: { label: "Unmatched", dot: "bg-red-500", text: "text-red-700" },
};

const EXCEPTION_CATEGORIES: MatchCategory[] = ["awaiting_receipt", "no_match"];

function formatAmount(value: number): string {
  return value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** Derives a "2025年5-6月"-style period label from the real match dates —
 * never guessed, always the actual min/max month present in the data. */
function derivePeriodLabel(matches: TransactionMatch[]): string {
  const dates = matches.map((m) => m.date).filter(Boolean).sort();
  if (dates.length === 0) return "";

  const first = dates[0];
  const last = dates[dates.length - 1];
  const [firstYear, firstMonth] = first.split("-");
  const [lastYear, lastMonth] = last.split("-");

  if (firstYear === lastYear && firstMonth === lastMonth) {
    return `${firstYear}年${Number(firstMonth)}月`;
  }
  if (firstYear === lastYear) {
    return `${firstYear}年${Number(firstMonth)}-${Number(lastMonth)}月`;
  }
  return `${firstYear}年${Number(firstMonth)}月-${lastYear}年${Number(lastMonth)}月`;
}

function exportMatchesToCsv(matches: TransactionMatch[]) {
  const header = ["Status", "Date", "Counterparty", "Reason", "Out", "In"];
  const rows = matches.map((m) => [
    STATUS_BADGE[m.category].label,
    m.date,
    m.counterparty_name ?? "",
    m.reason,
    m.direction === "out" ? m.amount.toFixed(2) : "",
    m.direction === "in" ? m.amount.toFixed(2) : "",
  ]);
  const csv = [header, ...rows]
    .map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(","))
    .join("\n");

  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "reconciliation.csv";
  link.click();
  URL.revokeObjectURL(url);
}

export function ReconciledBoard({ result }: ReconciledBoardProps) {
  const [showExceptionsOnly, setShowExceptionsOnly] = useState(false);

  const counts = useMemo(() => {
    const tally = { matched: 0, noDoc: 0, review: 0, unmatched: 0 };
    for (const m of result.matches) {
      if (m.category === "matched_invoice" || m.category === "matched_batch") tally.matched += 1;
      else if (m.category === "internal_transfer") tally.noDoc += 1;
      else if (m.category === "awaiting_receipt") tally.review += 1;
      else if (m.category === "no_match") tally.unmatched += 1;
    }
    return tally;
  }, [result.matches]);

  const exceptionCount = counts.review + counts.unmatched;
  const period = useMemo(() => derivePeriodLabel(result.matches), [result.matches]);

  const visibleMatches = showExceptionsOnly
    ? result.matches.filter((m) => EXCEPTION_CATEGORIES.includes(m.category))
    : result.matches;

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">
            Step 3 · Reconciled 對賬結果
          </p>
          <h1 className="mt-1 text-xl font-bold text-gray-900">
            Bankbook · 銀行帳簿{period ? ` · ${period}` : ""}
          </h1>
        </div>
        <div className="flex items-center gap-4 text-sm">
          <span className="flex items-center gap-1.5 text-gray-600">
            <span className="h-2 w-2 rounded-full bg-green-500" /> {counts.matched} matched
          </span>
          <span className="flex items-center gap-1.5 text-gray-600">
            <span className="h-2 w-2 rounded-full bg-gray-400" /> {counts.noDoc} no doc
          </span>
          <span className="flex items-center gap-1.5 text-gray-600">
            <span className="h-2 w-2 rounded-full bg-amber-500" /> {counts.review} review
          </span>
          <span className="flex items-center gap-1.5 text-gray-600">
            <span className="h-2 w-2 rounded-full bg-red-500" /> {counts.unmatched} unmatched
          </span>
        </div>
      </div>

      <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
        <div className="grid grid-cols-[130px_100px_1fr_130px_130px] gap-2 border-b border-gray-100 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wide text-gray-400">
          <span>Status 狀態</span>
          <span>Date</span>
          <span>Counterparty · Category</span>
          <span className="text-right">Out 支出</span>
          <span className="text-right">In 存入</span>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          {visibleMatches.map((m, i) => {
            const badge = STATUS_BADGE[m.category];
            return (
              <div
                key={i}
                className="grid grid-cols-[130px_100px_1fr_130px_130px] items-center gap-2 border-b border-gray-50 px-4 py-2.5 text-sm"
              >
                <span className={`flex items-center gap-1.5 font-medium ${badge.text}`}>
                  <span className={`h-2 w-2 rounded-full ${badge.dot}`} /> {badge.label}
                </span>
                <span className="text-gray-700">{m.date}</span>
                <div className="min-w-0">
                  <p className="truncate text-gray-900">{m.counterparty_name || "—"}</p>
                  <p className="truncate text-xs text-[#7B52AE]">{m.reason}</p>
                </div>
                <span className="text-right text-red-700">
                  {m.direction === "out" ? formatAmount(m.amount) : "—"}
                </span>
                <span className="text-right text-gray-900">
                  {m.direction === "in" ? formatAmount(m.amount) : "—"}
                </span>
              </div>
            );
          })}
        </div>

        <div className="flex items-center justify-between border-t border-gray-100 bg-white px-4 py-3">
          <button
            type="button"
            onClick={() => exportMatchesToCsv(result.matches)}
            className="rounded-lg border border-gray-200 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50"
          >
            Export 匯出
          </button>
          {exceptionCount > 0 && (
            <button
              type="button"
              onClick={() => setShowExceptionsOnly((prev) => !prev)}
              className="rounded-lg bg-[#7B52AE] px-4 py-2 text-sm font-medium text-white hover:bg-[#6B4599]"
            >
              {showExceptionsOnly
                ? "Show all rows"
                : `Review ${exceptionCount} exception${exceptionCount > 1 ? "s" : ""} →`}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
