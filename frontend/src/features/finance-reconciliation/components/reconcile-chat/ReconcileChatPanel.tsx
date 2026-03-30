import { useEffect, useRef, useState, useCallback, useMemo } from "react";
import { Loader2, X, MoreHorizontal, Send, Mic, Square } from "lucide-react";
import { useReconcileChatStore } from "../../state/reconcileChatSlice";
import { useVoiceRecorder } from "../../../../hooks/useVoiceRecorder";
import { ChatMessageBubble } from "./ChatMessageBubble";
import { ResizeHandle } from "./ResizeHandle";
import RedirectConfirmationModal from "../../../../components/RedirectConfirmationModal";

export function ReconcileChatPanel() {
  const {
    messages,
    isExpanded,
    panelHeight,
    panelWidth,
    loading,
    pendingUiAction,
    setPanelHeight,
    setPanelWidth,
    toggleExpand,
    sendMessage,
    sendVoiceAudio,
    clearPendingUiAction,
  } = useReconcileChatStore();
  const [draft, setDraft] = useState("");

  const handleVoiceRecorded = useCallback(
    async (blob: Blob) => {
      await sendVoiceAudio(blob);
    },
    [sendVoiceAudio]
  );

  const {
    isRecording,
    isProcessing,
    elapsedSeconds,
    error: voiceError,
    startRecording,
    stopRecording,
  } = useVoiceRecorder(handleVoiceRecorded);

  const formatTime = (s: number) =>
    `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  const panelRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Grab the last agent message to display as context in the redirect modal
  const lastAgentMessage = useMemo(() => {
    if (!pendingUiAction) return undefined;
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === "agent") return messages[i].content;
    }
    return undefined;
  }, [pendingUiAction, messages]);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, loading]);

  if (!isExpanded) return null;
  const showEmpty = messages.length === 0;
  const quickChips = [
    "Explain Omni-Agent security features",
    "List Omni-Agent uses",
    "Compare Omni-Agent with ChatGPT",
  ];

  return (
    <div
      ref={panelRef}
      style={{ height: panelHeight, flex: 1 }}
      className="relative flex flex-col bg-white"
    >
      {/* Left edge drag handle for width */}
      <div
        onMouseDown={(e) => {
          e.preventDefault();
          const startX = e.clientX;
          const startWidth = panelRef.current?.offsetWidth ?? panelWidth;

          const onMove = (ev: MouseEvent) => {
            const delta = startX - ev.clientX; // dragging left increases width
            setPanelWidth(startWidth + delta);
          };

          const onUp = () => {
            document.removeEventListener("mousemove", onMove);
            document.removeEventListener("mouseup", onUp);
          };

          document.addEventListener("mousemove", onMove);
          document.addEventListener("mouseup", onUp);
        }}
        className="absolute inset-y-0 -left-1 w-2 cursor-col-resize"
        style={{ touchAction: "none" }}
        aria-label="Resize width"
      />

      <div className="flex items-center justify-between px-4 py-2 border-b border-gray-200 bg-white">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-full bg-[#ecefff] flex items-center justify-center text-[#4b5df6] text-sm font-semibold">
            O
          </div>
          <div className="text-sm font-medium text-gray-800">Omni-Agent</div>
        </div>
        <div className="flex items-center gap-1">
          <button
            className="p-1.5 rounded-md text-gray-400 hover:text-gray-600 hover:bg-gray-100 transition-colors"
            aria-label="More"
          >
            <MoreHorizontal className="h-4 w-4" />
          </button>
        <button
          onClick={toggleExpand}
          className="p-1 rounded-md text-gray-400 hover:text-gray-600 hover:bg-gray-100 transition-colors"
          aria-label="Close omni-agent"
        >
          <X className="h-4 w-4" />
        </button>
        </div>
      </div>

      <ResizeHandle onResize={setPanelHeight} panelRef={panelRef} />

      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto px-4 py-3 space-y-3 bg-[#f7f8fb]"
      >
        {showEmpty ? (
            <div className="flex flex-col items-start gap-4 pt-2">
              <div className="text-lg font-semibold text-gray-900 leading-tight">
                Hello!
              </div>
              <div className="text-sm text-gray-600">
              How can I help you today?
            </div>
            <div className="flex flex-wrap gap-2">
              {quickChips.map((chip) => (
                <button
                  key={chip}
                  onClick={() => sendMessage(chip)}
                  className="px-3 py-1.5 rounded-full text-sm bg-white border border-gray-200 shadow-sm hover:shadow transition-all"
                >
                  {chip}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <>
            {messages.map((msg) => (
              <ChatMessageBubble key={msg.id} message={msg} />
            ))}

            {loading && (
              <div className="flex items-center gap-2 text-sm text-gray-400">
                <Loader2 className="h-4 w-4 animate-spin" />
                Agent is thinking...
              </div>
            )}
          </>
        )}
      </div>

      {/* Input bar */}
      <div className="border-t border-gray-200 bg-white px-3 py-2 space-y-1">
        {/* Voice recording overlay */}
        {isRecording && (
          <div className="flex items-center gap-3 px-1 py-1.5">
            <span className="relative flex h-2.5 w-2.5">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-75" />
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-red-500" />
            </span>
            <span className="text-xs text-gray-600">Recording...</span>
            <span className="text-xs font-mono text-gray-400">
              {formatTime(elapsedSeconds)}
            </span>
            <button
              type="button"
              onClick={stopRecording}
              className="ml-auto flex h-7 w-7 items-center justify-center rounded-lg bg-red-100 text-red-600 hover:bg-red-200 transition-colors"
              aria-label="Stop recording"
            >
              <Square className="h-3 w-3" fill="currentColor" />
            </button>
          </div>
        )}

        {/* Voice processing indicator */}
        {isProcessing && (
          <div className="flex items-center gap-2 px-1 py-1.5">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-gray-400" />
            <span className="text-xs text-gray-500">Transcribing...</span>
          </div>
        )}

        {/* Voice error */}
        {voiceError && !isRecording && !isProcessing && (
          <div className="px-1 py-0.5">
            <span className="text-xs text-red-500">{voiceError}</span>
          </div>
        )}

        <div className="flex items-center gap-2">
          <input
            type="text"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                if (!loading && draft.trim()) {
                  sendMessage(draft.trim());
                  setDraft("");
                }
              }
            }}
            placeholder="Ask Omni-Agent..."
            className="flex-1 text-sm text-black px-3 py-2 rounded-md border border-gray-200 focus:outline-none focus:ring-2 focus:ring-indigo-100 focus:border-indigo-300"
            disabled={loading || isRecording}
          />
          {draft.trim() ? (
            <button
              onClick={() => {
                if (!loading && draft.trim()) {
                  sendMessage(draft.trim());
                  setDraft("");
                }
              }}
              disabled={loading}
              className="h-9 w-9 flex items-center justify-center rounded-lg bg-indigo-500 text-white disabled:bg-gray-200 disabled:text-gray-400 transition-colors"
              aria-label="Send"
            >
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            </button>
          ) : (
            <button
              type="button"
              onClick={startRecording}
              disabled={loading || isRecording || isProcessing}
              className={`h-9 w-9 flex items-center justify-center rounded-lg transition-colors ${
                loading || isRecording || isProcessing
                  ? "bg-gray-200 text-gray-400 cursor-not-allowed"
                  : "bg-indigo-500 text-white hover:bg-indigo-600"
              }`}
              aria-label="Start voice input"
            >
              <Mic className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Voice-agent / intent redirect confirmation */}
      <RedirectConfirmationModal
        uiAction={pendingUiAction}
        onClose={clearPendingUiAction}
        message={lastAgentMessage}
      />
    </div>
  );
}
