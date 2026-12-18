import { StatementUploadHero } from "../components/reconcile-upload/StatementUploadHero";
import { useReconcileSessionStore } from "../state/reconcileSessionStore";

export default function ReconcilePage() {
  const setActiveFile = useReconcileSessionStore((s) => s.setActiveFile);
  const clearSession = useReconcileSessionStore((s) => s.clearSession);

  // This page only renders at the `empty`/`error` stage (the route guard keeps
  // every other stage on the workspace), so it's always the upload drop zone.
  return (
    <div className="flex flex-1 flex-col items-center bg-[#F5F5F7] p-6 text-gray-900">
      <div className="w-full max-w-4xl">
        <StatementUploadHero onFileAccepted={setActiveFile} onFileCleared={clearSession} />
      </div>
    </div>
  );
}
