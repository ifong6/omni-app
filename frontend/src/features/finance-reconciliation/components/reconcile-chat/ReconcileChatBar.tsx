import { useState, useRef, useCallback, useImperativeHandle, forwardRef } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowUp, Mic, Square, Loader2 } from "lucide-react";
import { useReconcileChatStore } from "../../state/reconcileChatSlice";
import { useVoiceRecorder } from "../../../../hooks/useVoiceRecorder";
import {
  ChatFileAttach,
  AttachedFileList,
  type AttachedFile,
} from "../../../../components/ChatFileAttach/ChatFileAttach";

interface ReconcileChatBarProps {
  placeholder?: string;
  variant?: "default" | "home";
}

export interface ReconcileChatBarHandle {
  focus: () => void;
}

export const ReconcileChatBar = forwardRef<ReconcileChatBarHandle, ReconcileChatBarProps>(function ReconcileChatBar({
  placeholder = "Ask Omnigence agent...",
  variant = "default",
}, ref) {
  const [input, setInput] = useState("");
  const [attachedFiles, setAttachedFiles] = useState<AttachedFile[]>([]);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const navigate = useNavigate();
  const { sendMessage, sendVoiceAudio, loading, toggleExpand, isExpanded, messages, pendingIntent, setPendingIntent } =
    useReconcileChatStore();

  const handleVoiceRecorded = useCallback(
    async (blob: Blob) => {
      await sendVoiceAudio(blob);
      navigate('/chat');
    },
    [sendVoiceAudio, navigate]
  );

  const {
    isRecording,
    isProcessing,
    elapsedSeconds,
    error: voiceError,
    startRecording,
    stopRecording,
  } = useVoiceRecorder(handleVoiceRecorded);

  useImperativeHandle(ref, () => ({
    focus: () => textareaRef.current?.focus(),
  }));

  const canSend = input.trim().length > 0 && !loading;

  const autoResize = useCallback(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, []);

  const handleSend = () => {
    if (!canSend) return;
    sendMessage(input.trim());
    setInput("");
    setAttachedFiles([]);
    navigate('/chat');
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const formatTime = (s: number) =>
    `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

  const isHome = variant === "home";

  return (
    <div className={`px-6 pt-2 ${isHome ? "pb-4 bg-transparent" : "pb-16 bg-[#F5F5F7]"}`}>
      <div className="mx-auto max-w-3xl">
        <div className={`flex flex-col rounded-2xl border border-gray-200 bg-white shadow-sm ${isHome ? "px-5 pt-4 pb-3" : "px-4 pt-3 pb-2.5"}`}>
          {/* Attached files – shown above the input */}
          <AttachedFileList
            files={attachedFiles}
            onRemove={(id) =>
              setAttachedFiles((prev) => prev.filter((f) => f.id !== id))
            }
          />

          {/* Intent badge */}
          {pendingIntent && isHome && (
            <div className="flex items-center gap-1.5 mb-2">
              <span className="inline-flex items-center gap-1 rounded-full bg-purple-50 border border-purple-200 px-2.5 py-0.5 text-xs font-medium text-purple-700">
                {pendingIntent.replace(':', ' → ')}
                <button
                  type="button"
                  onClick={() => setPendingIntent(null)}
                  className="ml-0.5 text-purple-400 hover:text-purple-600"
                  aria-label="Clear intent"
                >
                  ✕
                </button>
              </span>
            </div>
          )}

          {/* Textarea */}
          <textarea
            ref={textareaRef}
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              autoResize();
            }}
            onKeyDown={handleKeyDown}
            disabled={loading || isRecording}
            rows={isHome ? 2 : 1}
            placeholder={placeholder}
            className={`w-full resize-none bg-transparent text-gray-900 outline-none placeholder:text-gray-400 disabled:cursor-not-allowed disabled:opacity-50 ${isHome ? "text-base min-h-[56px]" : "text-sm min-h-[24px]"}`}
          />

          {/* Voice recording overlay */}
          {isRecording && (
            <div className="flex items-center gap-3 px-1 py-2">
              <span className="relative flex h-3 w-3">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-3 w-3 bg-red-500" />
              </span>
              <span className="text-sm text-gray-600">Recording...</span>
              <span className="text-sm font-mono text-gray-400">
                {formatTime(elapsedSeconds)}
              </span>
              <button
                type="button"
                onClick={stopRecording}
                className="ml-auto flex h-8 w-8 items-center justify-center rounded-lg bg-red-100 text-red-600 hover:bg-red-200 transition-colors"
                aria-label="Stop recording"
              >
                <Square className="h-3.5 w-3.5" fill="currentColor" />
              </button>
            </div>
          )}

          {/* Voice processing indicator */}
          {isProcessing && (
            <div className="flex items-center gap-2 px-1 py-2">
              <Loader2 className="h-4 w-4 animate-spin text-gray-400" />
              <span className="text-sm text-gray-500">Transcribing...</span>
            </div>
          )}

          {/* Voice error */}
          {voiceError && !isRecording && !isProcessing && (
            <div className="px-1 py-1">
              <span className="text-xs text-red-500">{voiceError}</span>
            </div>
          )}

          {/* Bottom toolbar */}
          <div className="flex items-center justify-between mt-2">
            <div className="flex items-center gap-1">
              <ChatFileAttach
                files={attachedFiles}
                onFilesChange={setAttachedFiles}
                disabled={loading}
              />
              {!isHome && messages.length > 0 && (
                <button
                  type="button"
                  onClick={toggleExpand}
                  className="flex h-7 w-7 items-center justify-center rounded-lg text-gray-400 hover:bg-gray-100 hover:text-gray-600 transition-colors"
                  aria-label={isExpanded ? "Collapse chat" : "Expand chat"}
                >
                  <svg
                    className={`h-4 w-4 transition-transform ${isExpanded ? "rotate-180" : ""}`}
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={2}
                  >
                    <path d="M18 15l-6-6-6 6" />
                  </svg>
                </button>
              )}
            </div>

            <div className="flex items-center gap-1.5">
              {canSend ? (
                <button
                  type="button"
                  onClick={handleSend}
                  className={`flex items-center justify-center rounded-full shadow-sm transition-colors ${
                    isHome ? "h-10 w-10" : "h-9 w-9"
                  } bg-emerald-400 text-white hover:bg-emerald-500`}
                  aria-label="Send message"
                >
                  <ArrowUp className={isHome ? "h-5 w-5" : "h-4 w-4"} strokeWidth={2.5} />
                </button>
              ) : (
                <button
                  type="button"
                  onClick={startRecording}
                  disabled={loading || isRecording || isProcessing}
                  className={`flex items-center justify-center rounded-full shadow-sm transition-colors ${
                    isHome ? "h-10 w-10" : "h-9 w-9"
                  } ${
                    loading || isRecording || isProcessing
                      ? "bg-gray-100 text-gray-400 cursor-not-allowed"
                      : "bg-emerald-400 text-white hover:bg-emerald-500"
                  }`}
                  aria-label="Start voice input"
                >
                  <Mic className={isHome ? "h-5 w-5" : "h-4 w-4"} strokeWidth={2.5} />
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
});
