import { useState } from "react";
import { Pencil } from "lucide-react";
import type { Transaction } from "../../types/statementExtraction";
import { isLowConfidenceTransaction } from "../../utils/flaggedTransactions";

interface ImportedTransactionsTableProps {
  transactions: Transaction[];
}

const BALANCE_TOLERANCE = 0.01;

function formatAmount(value: number): string {
  return value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** Only claims the closing balance ties out if every consecutive row with a
 * known balance actually reconciles — never asserted unless genuinely true. */
function balancesTieToClosingFigure(transactions: Transaction[]): boolean {
  const withBalance = transactions.filter((t) => t.balance !== null && t.balance !== undefined);
  if (withBalance.length < 2) return false;

  for (let i = 1; i < withBalance.length; i++) {
    const prev = withBalance[i - 1];
    const curr = withBalance[i];
    const expected = (prev.balance as number) + curr.deposit - curr.withdrawal;
    if (Math.abs(expected - (curr.balance as number)) > BALANCE_TOLERANCE) {
      return false;
    }
  }
  return true;
}

export function ImportedTransactionsTable({ transactions }: ImportedTransactionsTableProps) {
  const [names, setNames] = useState<Record<number, string>>({});
  const [editingIndex, setEditingIndex] = useState<number | null>(null);

  const tiesOut = balancesTieToClosingFigure(transactions);

  return (
    <div className="flex flex-1 flex-col overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
      <div className="grid grid-cols-[110px_1fr_140px_140px] gap-2 border-b border-gray-100 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wide text-gray-400">
        <span>Date</span>
        <span>Counterparty 對方</span>
        <span className="text-right">Out 支出</span>
        <span className="text-right">In 存入</span>
      </div>

      <div className="flex-1 overflow-y-auto">
        {transactions.map((t, i) => {
          const flagged = isLowConfidenceTransaction(t);
          const displayName = names[i] ?? t.counterparty_name ?? "";

          return (
            <div
              key={i}
              className={`grid grid-cols-[110px_1fr_140px_140px] items-center gap-2 border-b border-gray-50 px-4 py-2.5 text-sm ${
                flagged ? "bg-amber-50" : ""
              }`}
            >
              <span className="text-gray-700">{t.date}</span>

              {editingIndex === i ? (
                <input
                  autoFocus
                  defaultValue={displayName}
                  onBlur={(e) => {
                    setNames((prev) => ({ ...prev, [i]: e.target.value }));
                    setEditingIndex(null);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") (e.target as HTMLInputElement).blur();
                  }}
                  className="rounded-md border border-gray-300 px-2 py-1 text-sm outline-none focus:border-[#7B52AE]"
                />
              ) : (
                <div className="flex items-center gap-1.5">
                  <span className={flagged ? "font-medium text-amber-800" : "text-gray-900"}>
                    {displayName || "—"}
                  </span>
                  {flagged && (
                    <button
                      type="button"
                      onClick={() => setEditingIndex(i)}
                      className="text-amber-600 hover:text-amber-800"
                      aria-label="Edit counterparty name"
                    >
                      <Pencil className="h-3 w-3" />
                    </button>
                  )}
                </div>
              )}

              <span className="text-right text-red-700">
                {t.withdrawal > 0 ? formatAmount(t.withdrawal) : "—"}
              </span>
              <span className="text-right text-gray-900">
                {t.deposit > 0 ? formatAmount(t.deposit) : "—"}
              </span>
            </div>
          );
        })}
      </div>

      <div className="border-t border-green-100 bg-green-50 px-4 py-2.5 text-sm text-green-800">
        ✓ {transactions.length} rows imported
        {tiesOut ? " · balances tie to closing figure" : ""}
      </div>
    </div>
  );
}
