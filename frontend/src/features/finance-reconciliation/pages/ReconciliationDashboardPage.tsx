import { useEffect } from "react";
import { Search, Loader2 } from "lucide-react";
import { useReconciliationDashboardStore } from "../state/reconciliationDashboardSlice";
import { SummaryCards } from "../components/reconciliation-dashboard/SummaryCards";
import { ExceptionQueue } from "../components/reconciliation-dashboard/ExceptionQueue";
import { ExceptionDetail } from "../components/reconciliation-dashboard/ExceptionDetail";
import { AuditLogTable } from "../components/reconciliation-dashboard/AuditLogTable";

export default function ReconciliationDashboardPage() {
  const {
    runId,
    summary,
    exceptions,
    exceptionsTotal,
    selectedExceptionId,
    selectedExceptionDetail,
    diffRow,
    auditLogs,
    loading,
    error,
    statusFilter,
    issueTypeFilter,
    aiFixableFilter,
    setRunId,
    loadDashboard,
    selectException,
    loadAuditLogs,
    performAction,
    bulkApproveAiFixable,
    setStatusFilter,
    setIssueTypeFilter,
    setAiFixableFilter,
  } = useReconciliationDashboardStore();

  // load audit logs when exception is selected or run loads
  useEffect(() => {
    if (runId && summary) {
      loadAuditLogs(runId, selectedExceptionId ?? undefined);
    }
  }, [runId, summary, selectedExceptionId, loadAuditLogs]);

  const handleLoad = () => {
    if (runId.trim()) loadDashboard(runId.trim());
  };

  return (
    <div className="min-h-screen space-y-4 bg-[#F5F5F7] p-6">
      {/* ── run_id input ── */}
      <div className="flex items-center gap-3">
        <h1 className="text-lg font-semibold text-gray-900">Reconciliation Dashboard</h1>
        <div className="ml-auto flex items-center gap-2">
          <div className="relative">
            <Search className="absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              value={runId}
              onChange={(e) => setRunId(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleLoad()}
              placeholder="e.g. f6b2ee45-4788-43f7-93aa-f094616e0050"
              className="rounded border border-gray-300 py-1.5 pl-8 pr-3 text-sm text-gray-900 focus:border-blue-500 focus:outline-none"
            />
          </div>
          <button
            onClick={handleLoad}
            disabled={loading || !runId.trim()}
            className="flex items-center gap-1.5 rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Load
          </button>
        </div>
      </div>

      {/* ── error ── */}
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* ── empty state ── */}
      {!summary && !loading && (
        <div className="flex flex-col items-center justify-center py-24 text-gray-400">
          <Search className="mb-3 h-10 w-10" />
          <p className="text-sm">Enter a run ID to load the reconciliation dashboard</p>
        </div>
      )}

      {/* ── loaded content ── */}
      {summary && (
        <>
          {/* KPI row */}
          <SummaryCards summary={summary} />

          {/* two-column: queue + detail */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
            {/* left - exception queue (3 cols) */}
            <div className="lg:col-span-3" style={{ minHeight: 420 }}>
              <ExceptionQueue
                exceptions={exceptions}
                total={exceptionsTotal}
                selectedId={selectedExceptionId}
                statusFilter={statusFilter}
                issueTypeFilter={issueTypeFilter}
                aiFixableFilter={aiFixableFilter}
                loading={loading}
                onSelect={(id) => selectException(id)}
                onStatusFilter={setStatusFilter}
                onIssueTypeFilter={setIssueTypeFilter}
                onAiFixableFilter={setAiFixableFilter}
                onBulkApprove={bulkApproveAiFixable}
              />
            </div>

            {/* right - detail (2 cols) */}
            <div className="lg:col-span-2">
              {selectedExceptionDetail ? (
                <ExceptionDetail
                  exception={selectedExceptionDetail}
                  diffRow={diffRow}
                  loading={loading}
                  onAction={performAction}
                />
              ) : (
                <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-gray-300 bg-white p-8 text-sm text-gray-400">
                  Select an exception to view details
                </div>
              )}
            </div>
          </div>

          {/* audit log */}
          <AuditLogTable logs={auditLogs} />
        </>
      )}
    </div>
  );
}
