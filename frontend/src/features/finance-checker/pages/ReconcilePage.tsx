import { ReconcileRunPanel } from "../components/reconcile/ReconcileRunPanel";

export default function ReconcilePage() {
  return (
    <div className="flex flex-1 flex-col items-center bg-[#F5F5F7] p-6 text-gray-900">
      <div className="w-full max-w-4xl">
        <ReconcileRunPanel />
      </div>
    </div>
  );
}
