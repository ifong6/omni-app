import { AlertTriangle, RotateCcw, X } from "lucide-react";
import { useReconcileChatStore } from "../../state/reconcileChatSlice";

const SUPPORTED_TYPES = ["Invoice", "Quotation", "Purchase Order", "Receipt"];

/**
 * Shown when the backend rejects an uploaded document at the detection stage
 * (HTTP 400) because it is not a supported template type. Offers two paths:
 * re-upload a different file, or cancel/quit the template creation flow.
 */
export function UnsupportedDocModal() {
  const { unsupportedDocModal, retryTemplateUpload, cancelUnsupportedDocUpload } =
    useReconcileChatStore();

  if (!unsupportedDocModal.open) return null;

  const { fileName } = unsupportedDocModal;

  return (
    <div
      className="absolute inset-0 z-[60] flex items-center justify-center bg-black/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="unsupported-doc-title"
    >
      <div className="w-full max-w-sm rounded-xl bg-white shadow-xl">
        <div className="flex items-start gap-3 px-5 pt-5">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-amber-100 text-amber-600">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <div className="flex-1">
            <h2
              id="unsupported-doc-title"
              className="text-sm font-semibold text-gray-900"
            >
              Unsupported document type
            </h2>
            <p className="mt-1 text-sm leading-relaxed text-gray-600">
              {fileName ? (
                <>
                  We couldn&apos;t recognize{" "}
                  <span className="font-medium text-gray-800">{fileName}</span>{" "}
                  as a supported document.
                </>
              ) : (
                "We couldn't recognize this file as a supported document."
              )}
            </p>
          </div>
          <button
            onClick={cancelUnsupportedDocUpload}
            className="rounded-md p-1 text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="px-5 pt-3">
          <p className="text-xs font-medium uppercase tracking-wide text-gray-400">
            Supported types
          </p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {SUPPORTED_TYPES.map((type) => (
              <span
                key={type}
                className="rounded-md border border-gray-200 bg-gray-50 px-2 py-0.5 text-xs text-gray-600"
              >
                {type}
              </span>
            ))}
          </div>
        </div>

        <div className="mt-5 flex items-center justify-end gap-2 border-t border-gray-100 px-5 py-3">
          <button
            onClick={cancelUnsupportedDocUpload}
            className="rounded-lg border border-gray-300 px-4 py-2 text-sm font-medium text-gray-700 transition-colors hover:bg-gray-50"
          >
            Cancel
          </button>
          <button
            onClick={retryTemplateUpload}
            className="inline-flex items-center gap-1.5 rounded-lg bg-purple-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-purple-700"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Upload different file
          </button>
        </div>
      </div>
    </div>
  );
}
