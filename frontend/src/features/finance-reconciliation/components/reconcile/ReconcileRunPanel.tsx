import { useReconcileStore } from "../../state/reconcileSlice";
import { ReconcilePlanCard } from "./ReconcilePlanCard";
import { ReconcileFindings } from "./ReconcileFindings";

export function ReconcileRunPanel() {
  const {
    month,
    setMonth,
    plan,
    job,
    loading,
    buildPlan,
    confirmAndRun,
    reset,
  } = useReconcileStore();

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Reconcile</h2>
        {(plan || job) && (
          <button
            onClick={reset}
            className="rounded border border-gray-300 px-3 py-1 text-xs text-gray-600 hover:bg-gray-50"
          >
            Reset
          </button>
        )}
      </div>

      {/* Month selector */}
      <div className="flex items-end gap-3">
        <div>
          <label className="mb-1 block text-xs font-medium text-gray-500">
            Month
          </label>
          <input
            type="month"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            className="rounded border border-gray-300 px-3 py-2 text-sm"
          />
        </div>

        {!plan && !job && (
          <button
            onClick={buildPlan}
            disabled={loading}
            className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? "Building plan..." : "Build Plan"}
          </button>
        )}
      </div>

      {/* Plan card (plan-before-run) */}
      {plan && !job && (
        <ReconcilePlanCard
          plan={plan}
          onConfirm={confirmAndRun}
          loading={loading}
        />
      )}

      {/* Results */}
      {job && <ReconcileFindings job={job} />}
    </div>
  );
}
