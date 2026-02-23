import type { ReconcilePlan } from "../../types";

interface ReconcilePlanCardProps {
  plan: ReconcilePlan;
  onConfirm: () => void;
  loading?: boolean;
}

export function ReconcilePlanCard({
  plan,
  onConfirm,
  loading,
}: ReconcilePlanCardProps) {
  return (
    <div className="rounded-lg border border-blue-200 bg-blue-50 p-4">
      <h3 className="mb-3 text-sm font-semibold text-blue-900">
        Reconcile Plan
      </h3>

      <div className="grid grid-cols-2 gap-4 text-sm">
        <PlanRow label="Month" value={plan.month} />
        <PlanRow label="Estimated Rows" value={String(plan.estimatedRows)} />
        <PlanRow
          label="Bankbook"
          value={`${plan.bankbookFile} / ${plan.bankbookSheet}`}
        />
        <PlanRow
          label="Statement"
          value={`${plan.statementFile} / ${plan.statementSheet}`}
        />
      </div>

      <div className="mt-4 flex gap-2">
        <button
          onClick={onConfirm}
          disabled={loading}
          className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {loading ? "Running..." : "Confirm & Run"}
        </button>
      </div>
    </div>
  );
}

function PlanRow({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-blue-600">{label}</p>
      <p className="font-medium text-blue-900">{value}</p>
    </div>
  );
}
