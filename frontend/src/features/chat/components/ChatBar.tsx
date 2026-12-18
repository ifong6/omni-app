import { useState, useRef, useCallback, useImperativeHandle, forwardRef } from "react";
import { ArrowUp, Check, Mic, X } from "lucide-react";
import { useChatStore } from "../state/chatSlice";
import { useVoiceRecorder } from "../../../hooks/useVoiceRecorder";
import {
  ChatFileAttach,
  AttachedFileList,
  type AttachedFile,
} from "../../../components/ChatFileAttach/ChatFileAttach";

interface ChatBarProps {
  placeholder?: string;
  variant?: "default" | "home";
}

export interface ChatBarHandle {
  focus: () => void;
}

export const ChatBar = forwardRef<ChatBarHandle, ChatBarProps>(function ChatBar({
  placeholder = "Ask Omnigence agent...",
  variant = "default",
}, ref) {
  const [input, setInput] = useState("");
  const [attachedFiles, setAttachedFiles] = useState<AttachedFile[]>([]);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const { sendMessage, loading, toggleExpand, isExpanded, messages, pendingIntent, setPendingIntent, setExpanded } =
    useChatStore();

  const handleVoiceCommit = useCallback(
    (text: string) => {
      setInput((prev) => (prev.trim() ? prev.trimEnd() + " " + text : text));
      requestAnimationFrame(() => {
        const el = textareaRef.current;
        if (el) {
          el.focus();
          el.style.height = "auto";
          el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
        }
      });
    },
    []
  );

  const {
    isRecording,
    liveTranscript,
    error: voiceError,
    startRecording,
    stopRecording,
    cancelRecording,
  } = useVoiceRecorder(handleVoiceCommit);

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
    setExpanded(true);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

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
            value={isRecording ? liveTranscript : input}
            onChange={(e) => {
              setInput(e.target.value);
              autoResize();
            }}
            onKeyDown={handleKeyDown}
            readOnly={isRecording}
            disabled={loading && !isRecording}
            rows={isHome ? 2 : 1}
            placeholder={isRecording ? "Listening..." : placeholder}
            className={`w-full resize-none bg-transparent text-gray-900 outline-none placeholder:text-gray-400 disabled:cursor-not-allowed disabled:opacity-50 ${isHome ? "text-base min-h-[56px]" : "text-sm min-h-[24px]"}`}
          />

          {/* Voice error */}
          {voiceError && !isRecording && (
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
              {isRecording ? (
                <div className="flex items-center overflow-hidden rounded-full border border-gray-200">
                  <button
                    type="button"
                    onClick={cancelRecording}
                    className={`flex items-center justify-center text-gray-500 transition-colors hover:bg-gray-100 ${
                      isHome ? "h-10 w-10" : "h-9 w-9"
                    }`}
                    aria-label="Cancel recording"
                  >
                    <X className={isHome ? "h-5 w-5" : "h-4 w-4"} />
                  </button>
                  <div className="h-5 w-px bg-gray-200" />
                  <button
                    type="button"
                    onClick={stopRecording}
                    className={`flex items-center justify-center text-gray-700 transition-colors hover:bg-gray-100 ${
                      isHome ? "h-10 w-10" : "h-9 w-9"
                    }`}
                    aria-label="Use transcript"
                  >
                    <Check className={isHome ? "h-5 w-5" : "h-4 w-4"} />
                  </button>
                </div>
              ) : canSend ? (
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
                  disabled={loading}
                  className={`flex items-center justify-center rounded-full shadow-sm transition-colors ${
                    isHome ? "h-10 w-10" : "h-9 w-9"
                  } ${
                    loading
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
