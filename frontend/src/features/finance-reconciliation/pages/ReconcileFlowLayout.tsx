import { useEffect } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { ReconcileAgentPanel } from "../components/reconcile-agent/ReconcileAgentPanel";
import { canonicalPathForStage, useReconcileSessionStore } from "../state/reconcileSessionStore";

export default function ReconcileFlowLayout() {
  const stage = useReconcileSessionStore((s) => s.stage);
  const { pathname } = useLocation();
  const navigate = useNavigate();

  // Single source of navigation for the reconcile flow: keep the URL matching
  // the flow stage. Handles refresh recovery (store resets to `empty` → upload)
  // and blocks landing on a page that doesn't match the stage.
  const canonical = canonicalPathForStage(stage);
  useEffect(() => {
    if (pathname !== canonical) {
      navigate(canonical, { replace: true });
    }
  }, [pathname, canonical, navigate]);

  return (
    <div className="flex flex-1 overflow-hidden">
      <div className="min-h-0 flex-1 overflow-y-auto">
        <Outlet />
      </div>
      <ReconcileAgentPanel />
    </div>
  );
}
