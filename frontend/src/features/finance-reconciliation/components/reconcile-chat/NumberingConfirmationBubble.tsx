import { useMemo, useState } from "react";
import { Bot, FileText, AlertTriangle, Check } from "lucide-react";
import type { ChatMessage } from "../../types";
import { useReconcileChatStore } from "../../state/reconcileChatSlice";

interface NumberingConfirmationBubbleProps {
  message: ChatMessage;
}

interface DetectedNumberingShape {
  format_pattern?: string;
  example_value?: string;
  explanation?: string;
  segments?: Array<{ type?: string; value?: string; description?: string }>;
}

export function NumberingConfirmationBubble({ message }: NumberingConfirmationBubbleProps) {
  const { confirmNumbering, cancelNumbering } = useReconcileChatStore();
  const numberingData = message.numberingData;

  const [editedName, setEditedName] = useState(numberingData?.suggestedName || "");

  const detected = useMemo<DetectedNumberingShape | null>(() => {
    if (!numberingData?.detectedNumbering) return null;
    const raw = numberingData.detectedNumbering as Record<string, unknown>;
    // Backend keys detected_numbering by field_key (e.g. "invoice_number",
    // "quotation_number"), not by doc type. Iterate values to find the entry.
    for (const value of Object.values(raw)) {
      if (
        value &&
        typeof value === "object" &&
        "format_pattern" in (value as object)
      ) {
        return value as DetectedNumberingShape;
      }
    }
    // Fallback: maybe the dict itself is already flat
    if (typeof raw.format_pattern === "string") return raw as DetectedNumberingShape;
    return null;
  }, [numberingData]);

  if (!numberingData) return null;

  const isPending = numberingData.status === "pending";
  const isConfirmed = numberingData.status === "confirmed";
  const isCancelled = numberingData.status === "cancelled";

  const docTypeMismatch =
    numberingData.expectedDocType &&
    numberingData.detectedDocType &&
    numberingData.expectedDocType.toLowerCase() !== numberingData.detectedDocType.toLowerCase();

  const handleConfirm = () => {
    const trimmed = editedName.trim();
    if (!trimmed) return;
    confirmNumbering(message.id, trimmed);
  };

  const handleCancel = () => {
    cancelNumbering(message.id);
  };

  return (
    <div className="flex items-start gap-2 flex-row">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gray-100 text-gray-600">
        <Bot className="h-4 w-4" />
      </div>

      <div className="max-w-[85%] rounded-xl bg-gray-100 text-gray-800 text-sm leading-relaxed overflow-hidden">
        {/* Header */}
        <div className="px-3.5 pt-2.5 pb-2">
          <p className="font-medium text-gray-800">
            I detected the numbering pattern from your document.
          </p>
          <p className="text-xs text-gray-500 mt-0.5">
            Review the details below and confirm to start template creation.
          </p>
        </div>

        {/* File chip + doc type chip */}
        <div className="px-3.5 pb-2 flex flex-wrap items-center gap-1.5">
          {numberingData.fileName && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white border border-gray-200 text-xs text-gray-600">
              <FileText className="h-3 w-3" />
              {numberingData.fileName}
            </span>
          )}
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-purple-50 border border-purple-200 text-xs text-purple-700 capitalize">
            {numberingData.detectedDocType}
          </span>
          {docTypeMismatch && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-50 border border-amber-200 text-xs text-amber-700">
              <AlertTriangle className="h-3 w-3" />
              Expected {numberingData.expectedDocType}
            </span>
          )}
        </div>

        {/* Detected pattern */}
        {detected && (
          <div className="px-3.5 pb-2">
            <div className="rounded-lg bg-white border border-gray-200 px-3 py-2 space-y-1.5">
              {detected.format_pattern && (
                <div className="flex items-baseline gap-2">
                  <span className="text-[11px] font-medium uppercase tracking-wide text-gray-400">
                    Pattern
                  </span>
                  <code className="text-xs font-mono text-gray-800 break-all">
                    {detected.format_pattern}
                  </code>
                </div>
              )}
              {detected.example_value && (
                <div className="flex items-baseline gap-2">
                  <span className="text-[11px] font-medium uppercase tracking-wide text-gray-400">
                    Example
                  </span>
                  <code className="text-xs font-mono text-purple-700 break-all">
                    {detected.example_value}
                  </code>
                </div>
              )}
              {detected.explanation && (
                <p className="text-[11px] text-gray-500 leading-snug pt-0.5">
                  {detected.explanation}
                </p>
              )}
            </div>
          </div>
        )}

        {/* Template name input */}
        {isPending && (
          <div className="px-3.5 pb-2">
            <label className="block text-[11px] font-medium uppercase tracking-wide text-gray-400 mb-1">
              Template name
            </label>
            <input
              type="text"
              value={editedName}
              onChange={(e) => setEditedName(e.target.value)}
              placeholder="Enter a name for this template"
              className="w-full px-2.5 py-1.5 rounded-md border border-gray-200 bg-white text-xs text-gray-800 focus:outline-none focus:ring-2 focus:ring-purple-500/40 focus:border-purple-400"
            />
          </div>
        )}

        {/* Action bar */}
        {isPending && (
          <div className="px-3.5 pb-3 flex items-center justify-end gap-2">
            <button
              onClick={handleCancel}
              className="px-3 py-1.5 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 text-xs font-medium transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={handleConfirm}
              disabled={!editedName.trim()}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                editedName.trim()
                  ? "bg-purple-600 text-white hover:bg-purple-700"
                  : "bg-gray-200 text-gray-400 cursor-not-allowed"
              }`}
            >
              Confirm & Create
            </button>
          </div>
        )}

        {/* Resolved states */}
        {isConfirmed && (
          <div className="px-3.5 pb-2.5 flex items-center gap-1 text-xs text-green-600">
            <Check className="h-3.5 w-3.5" />
            Confirmed — starting template creation…
          </div>
        )}
        {isCancelled && (
          <div className="px-3.5 pb-2.5 text-xs text-gray-400">Cancelled</div>
        )}
      </div>
    </div>
  );
}
