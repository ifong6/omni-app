import { useRef } from "react";
import { Bot, Paperclip, X, Check } from "lucide-react";
import { useNavigate } from "react-router-dom";
import type { ChatMessage, AttachedFile } from "../../types/reconcile-chat";
import { useReconcileChatStore } from "../../state/reconcileChatSlice";

interface ConfirmationBubbleProps {
  message: ChatMessage;
}

export function ConfirmationBubble({ message }: ConfirmationBubbleProps) {
  const navigate = useNavigate();
  const { confirmAction, cancelAction, attachFilesToConfirmation, removeFileFromConfirmation } =
    useReconcileChatStore();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const isPending = message.confirmationStatus === "pending";
  const isConfirmed = message.confirmationStatus === "confirmed";
  const isCancelled = message.confirmationStatus === "cancelled";

  const handleConfirm = () => {
    confirmAction(message.id);
    if (message.uiAction) {
      navigate(message.uiAction.path, { state: message.uiAction.state });
    }
  };

  const handleCancel = () => {
    cancelAction(message.id);
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files) return;
    const attached: AttachedFile[] = Array.from(files).map((file) => ({
      file,
      name: file.name,
      id: `file-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    }));
    attachFilesToConfirmation(message.id, attached);
    e.target.value = "";
  };

  return (
    <div className="flex items-start gap-2 flex-row">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gray-100 text-gray-600">
        <Bot className="h-4 w-4" />
      </div>

      <div className="max-w-[85%] rounded-xl bg-gray-100 text-gray-800 text-sm leading-relaxed overflow-hidden">
        {/* Context text */}
        <div className="px-3.5 pt-2.5 pb-2">
          {message.content.split("\n").map((line, i) => (
            <p key={i} className={i > 0 ? "mt-1" : ""}>
              {line}
            </p>
          ))}
        </div>

        {isPending && (
          <>
            {/* Attached files */}
            {message.attachedFiles && message.attachedFiles.length > 0 && (
              <div className="px-3.5 pb-2 flex flex-wrap gap-1.5">
                {message.attachedFiles.map((f) => (
                  <span
                    key={f.id}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-white border border-gray-200 text-xs text-gray-600"
                  >
                    {f.name}
                    <button
                      onClick={() => removeFileFromConfirmation(message.id, f.id)}
                      className="text-gray-400 hover:text-gray-600"
                      aria-label={`Remove ${f.name}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
              </div>
            )}

            {/* Action bar */}
            <div className="px-3.5 pb-3 flex items-center gap-2">
              <button
                onClick={() => fileInputRef.current?.click()}
                className="flex items-center gap-1 text-xs text-gray-500 hover:text-gray-700 transition-colors"
              >
                <Paperclip className="h-3.5 w-3.5" />
                Attach files
              </button>
              <input
                ref={fileInputRef}
                type="file"
                multiple
                className="hidden"
                onChange={handleFileSelect}
              />

              <div className="ml-auto flex gap-2">
                <button
                  onClick={handleCancel}
                  className="px-3 py-1.5 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 text-xs font-medium transition-colors"
                >
                  Cancel
                </button>
                <button
                  onClick={handleConfirm}
                  className="px-3 py-1.5 bg-purple-600 text-white rounded-lg hover:bg-purple-700 text-xs font-medium transition-colors"
                >
                  Confirm
                </button>
              </div>
            </div>
          </>
        )}

        {/* Resolved states */}
        {isConfirmed && (
          <div className="px-3.5 pb-2.5 flex items-center gap-1 text-xs text-green-600">
            <Check className="h-3.5 w-3.5" />
            Confirmed
          </div>
        )}
        {isCancelled && (
          <div className="px-3.5 pb-2.5 text-xs text-gray-400">
            Cancelled
          </div>
        )}
      </div>
    </div>
  );
}
