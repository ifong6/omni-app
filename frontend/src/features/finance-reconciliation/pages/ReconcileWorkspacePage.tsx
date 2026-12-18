import { Link } from "react-router-dom";
import { useReconcileSessionStore } from "../state/reconcileSessionStore";
import { isLowConfidenceTransaction } from "../utils/flaggedTransactions";
import { StatementThumbnail } from "../components/reconcile-workspace/StatementThumbnail";
import { ImportedTransactionsTable } from "../components/reconcile-workspace/ImportedTransactionsTable";
import { ImportedTableSkeleton } from "../components/reconcile-workspace/ImportedTableSkeleton";
import { ReconcileStepper } from "../components/reconcile-workspace/ReconcileStepper";
import { ReconciledBoard } from "../components/reconcile-workspace/ReconciledBoard";
import { ReconciledBoardSkeleton } from "../components/reconcile-workspace/ReconciledBoardSkeleton";

export default function ReconcileWorkspacePage() {
  const { stage, activeFile, extraction, reconciliationResult } = useReconcileSessionStore();

  // Reconciled → Step-3 result board.
  if (stage === "reconciled" && reconciliationResult) {
    return (
      <div className="flex h-full min-h-0 flex-col overflow-hidden bg-[#F5F5F7] p-6">
        <ReconciledBoard result={reconciliationResult} />
      </div>
    );
  }

  // Reconcile confirmed, transcript still playing out → skeleton board.
  if (stage === "reconciling") {
    return (
      <div className="flex h-full min-h-0 flex-col overflow-hidden bg-[#F5F5F7] p-6">
        <ReconciledBoardSkeleton />
      </div>
    );
  }

  // Statement still parsing → loading import view (real thumbnail + skeleton table).
  if (stage === "parsing" && activeFile) {
    return (
      <div className="flex-1 bg-[#F5F5F7] p-6">
        <div className="flex flex-col gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">
              Step 1 · Importing 匯入中
            </p>
            <h1 className="mt-1 text-xl font-bold text-gray-900">Reading statement…</h1>
          </div>

          <ReconcileStepper states={["done", "active", "pending"]} />

          <div className="grid grid-cols-1 gap-4 md:grid-cols-[300px_1fr] md:items-start">
            <StatementThumbnail file={activeFile} />
            <ImportedTableSkeleton />
          </div>
        </div>
      </div>
    );
  }

  // Imported, awaiting reconcile confirmation → Step-1 table.
  if (stage === "imported" && activeFile && extraction) {
    const flaggedCount = extraction.transactions.filter(isLowConfidenceTransaction).length;
    return (
      <div className="flex-1 bg-[#F5F5F7] p-6">
        <div className="flex flex-col gap-4">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">
                Step 1 · Imported 匯入
              </p>
              <h1 className="mt-1 text-xl font-bold text-gray-900">Statement imported</h1>
            </div>
            {flaggedCount > 0 && (
              <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-700">
                ⚠ {flaggedCount} low-confidence cell{flaggedCount > 1 ? "s" : ""} flagged
              </span>
            )}
          </div>

          <ReconcileStepper states={["done", "done", "pending"]} />

          <div className="grid grid-cols-1 gap-4 md:grid-cols-[300px_1fr] md:items-start">
            <StatementThumbnail file={activeFile} />
            <ImportedTransactionsTable transactions={extraction.transactions} />
          </div>
        </div>
      </div>
    );
  }

  // `empty`/`error` (or a one-frame mismatch before the guard redirects) — the
  // route guard is already sending the user to the upload page.
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-3 bg-[#F5F5F7] p-6 text-center">
      <p className="text-sm text-gray-500">No imported statement yet — upload one to get started.</p>
      <Link
        to="/finance/reconcile/upload"
        className="text-sm font-medium text-[#7B52AE] no-underline hover:underline"
      >
        Go to upload
      </Link>
    </div>
  );
}
