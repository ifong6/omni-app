import { ReconcileFileUpload } from "../components/reconcile-upload/ReconcileFileUpload";

export default function FinanceWorkspace() {
  return (
    <div className="flex flex-1 flex-col bg-[#F5F5F7] text-gray-900 w-full h-full">
      <div className="w-full h-full max-w-[1200px] mx-auto px-8 py-8">
        <ReconcileFileUpload />
      </div>
    </div>
  );
}
