import { useEffect, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { ExternalLink, X } from "lucide-react";

export interface UiAction {
  type: string;
  path: string;
  state?: Record<string, unknown>;
}

interface RedirectConfirmationModalProps {
  /** The navigation action to confirm – modal is hidden when null. */
  uiAction: UiAction | null;
  /** Called after navigation or when the user dismisses the modal. */
  onClose: () => void;
  /** Optional agent message giving context for the redirect. */
  message?: string;
}

/** Friendly labels for known routes. */
const PATH_LABELS: Record<string, string> = {
  "/": "Home",
  "/library": "Template Library",
  "/dashboard": "Dashboard",
  "/preview": "Template Preview",
  "/settings": "Settings",
  "/profile": "Profile",
  "/finance": "Finance",
  "/finance/reconcile/upload": "Reconciliation",
  "/finance/reconciliationDashboard": "Reconciliation Dashboard",
  "/finance/storage": "Cloud Storage",
};

function labelForPath(path: string): string {
  return PATH_LABELS[path] || path;
}

/**
 * Reusable modal that asks the user to confirm before navigating to another
 * page.  Designed to be driven by the voice-agent `ui_action` payload but
 * works anywhere a programmatic redirect needs user consent.
 */
export default function RedirectConfirmationModal({
  uiAction,
  onClose,
  message,
}: RedirectConfirmationModalProps) {
  const navigate = useNavigate();

  const handleConfirm = useCallback(() => {
    if (!uiAction) return;
    navigate(uiAction.path, { state: uiAction.state });
    onClose();
  }, [uiAction, navigate, onClose]);

  // Close on Escape
  useEffect(() => {
    if (!uiAction) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [uiAction, onClose]);

  // Lock body scroll while open
  useEffect(() => {
    if (!uiAction) return;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = "";
    };
  }, [uiAction]);

  if (!uiAction) return null;

  const destination = labelForPath(uiAction.path);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Modal */}
      <div className="relative bg-white rounded-2xl shadow-2xl max-w-md w-full mx-4 p-6 animate-[scaleIn_0.2s_ease-out]">
        {/* Header */}
        <div className="flex items-start justify-between mb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-purple-100">
              <ExternalLink className="h-4.5 w-4.5 text-purple-600" />
            </div>
            <h2 className="text-lg font-semibold text-gray-900">
              Navigate to {destination}?
            </h2>
          </div>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600 transition-colors"
            aria-label="Close"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <p className="text-sm text-gray-600 mb-6">
          {message ||
            `You're about to be redirected to ${destination}. Would you like to continue?`}
        </p>

        {/* Actions */}
        <div className="flex gap-3">
          <button
            onClick={onClose}
            className="flex-1 px-4 py-2.5 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 font-medium transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={handleConfirm}
            className="flex-1 px-4 py-2.5 bg-purple-600 text-white rounded-lg hover:bg-purple-700 font-medium transition-colors"
          >
            Go to {destination}
          </button>
        </div>
      </div>
    </div>
  );
}
