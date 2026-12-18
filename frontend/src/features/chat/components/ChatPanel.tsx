import { useEffect, useRef, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import {
  Loader2, X, Check, Send, Mic, ArrowUp,
  ClipboardList, FileText, DollarSign, Briefcase, ArrowLeftRight,
} from "lucide-react";
import { useChatStore } from "../state/chatSlice";

// Quick-action chips shown above the composer (mirrors the Home composer).
// Without an intent: `prompt` is sent as a message, or `route` opens a page.
const QUICK_ACTIONS: ReadonlyArray<{
  id: number; label: string; intent: string | null; Icon: typeof Briefcase;
  placeholder: string | null; prompt?: string; route?: string;
}> = [
  { id: 1, label: "See active job", intent: null, Icon: Briefcase, placeholder: null, prompt: "Show my active jobs" },
  { id: 2, label: "Add new job", intent: "job:create", Icon: ClipboardList, placeholder: 'Describe the new job — e.g. "Company ABC, ELS Modeling"' },
  { id: 3, label: "Create quotation", intent: "quotation:create", Icon: FileText, placeholder: 'Describe the quotation — e.g. "Quote for steel beams, 500 units"' },
  { id: 4, label: "Issue invoice", intent: "invoice:create", Icon: DollarSign, placeholder: 'Describe the invoice — e.g. "Invoice for job #43, milestone 2"' },
  { id: 5, label: "Reconcile", intent: null, Icon: ArrowLeftRight, placeholder: null, route: "/finance/reconcile/upload" },
];

// Placeholder shown while a quick-action intent is pending.
const INTENT_PLACEHOLDERS: Record<string, string> = Object.fromEntries(
  QUICK_ACTIONS.filter((a) => a.intent && a.placeholder).map((a) => [a.intent as string, a.placeholder as string])
);
import type { AttachedFile as ConfirmationAttachedFile } from "../types/chat";
import { useVoiceRecorder } from "../../../hooks/useVoiceRecorder";
import { ChatMessageBubble } from "./ChatMessageBubble";
import { ResizeHandle } from "./ResizeHandle";
import { ThinkingBubble } from "./ThinkingBubble";
import { UnsupportedDocModal } from "./UnsupportedDocModal";
import {
  ChatFileAttach,
  AttachedFileList,
  type AttachedFile,
} from "../../../components/ChatFileAttach/ChatFileAttach";

interface ChatPanelProps {
  /** When true, fills parent container instead of using fixed height / resize handles */
  embedded?: boolean;
  /** Called when user clicks close — use for navigation in embedded mode */
  onClose?: () => void;
}

export function ChatPanel({ embedded = false, onClose }: ChatPanelProps) {
  const {
    messages,
    isExpanded,
    panelHeight,
    panelWidth,
    loading,
    liveSteps,
    setPanelHeight,
    setPanelWidth,
    toggleExpand,
    sendMessage,
    pendingUiAction,
    clearPendingUiAction,
    attachFilesToConfirmation,
    removeFileFromConfirmation,
    pendingIntent,
    pendingPlaceholder,
    setPendingIntent,
  } = useChatStore();
  const [draft, setDraft] = useState("");
  const [attachedFiles, setAttachedFiles] = useState<AttachedFile[]>([]);
  const [isDragOver, setIsDragOver] = useState(false);
  const dragCounter = useRef(0);
  const composerInputRef = useRef<HTMLInputElement>(null);

  const MAX_FILES = 5;
  const MAX_SIZE_MB = 10;
  const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];

  const pendingTemplateUploadMessage =
    [...messages]
      .reverse()
      .find(
        (m) =>
          m.role === "confirmation" &&
          m.confirmationStatus === "pending" &&
          m.uiAction?.type === "template_upload"
      ) || null;
  const isTemplateUploadPending = Boolean(pendingTemplateUploadMessage);
  const templateUploadFiles: AttachedFile[] = isTemplateUploadPending
    ? (pendingTemplateUploadMessage?.attachedFiles || []).map((f) => ({
        id: f.id,
        file: f.file,
      }))
    : [];

  const pushTemplateUploadFiles = useCallback(
    (files: AttachedFile[]) => {
      if (!pendingTemplateUploadMessage) return;
      const mapped: ConfirmationAttachedFile[] = files.map((f) => ({
        id: f.id,
        file: f.file,
        name: f.file.name,
      }));
      attachFilesToConfirmation(pendingTemplateUploadMessage.id, mapped, true);
    },
    [attachFilesToConfirmation, pendingTemplateUploadMessage]
  );

  const addDroppedFiles = useCallback(
    (fileList: FileList | null) => {
      if (!fileList || fileList.length === 0) return;
      const maxBytes = MAX_SIZE_MB * 1024 * 1024;

      if (isTemplateUploadPending && pendingTemplateUploadMessage) {
        const valid = Array.from(fileList).find((f) => f.size <= maxBytes);
        if (!valid) return;
        pushTemplateUploadFiles([
          {
            id: `${valid.name}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
            file: valid,
          },
        ]);
        return;
      }

      const remaining = MAX_FILES - attachedFiles.length;
      if (remaining <= 0) return;

      const newFiles: AttachedFile[] = [];
      for (const file of Array.from(fileList).slice(0, remaining)) {
        if (file.size > maxBytes) continue;
        const attached: AttachedFile = {
          id: `${file.name}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          file,
        };
        if (IMAGE_TYPES.includes(file.type)) {
          attached.preview = URL.createObjectURL(file);
        }
        newFiles.push(attached);
      }
      if (newFiles.length > 0) {
        setAttachedFiles((prev) => [...prev, ...newFiles]);
      }
    },
    [
      attachedFiles.length,
      isTemplateUploadPending,
      pendingTemplateUploadMessage,
      pushTemplateUploadFiles,
    ]
  );

  const handlePanelDragEnter = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter.current++;
    setIsDragOver(true);
  }, []);

  const handlePanelDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter.current--;
    if (dragCounter.current === 0) setIsDragOver(false);
  }, []);

  const handlePanelDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  }, []);

  const handlePanelDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      setIsDragOver(false);
      dragCounter.current = 0;
      addDroppedFiles(e.dataTransfer.files);
    },
    [addDroppedFiles]
  );

  const handleVoiceCommit = useCallback((text: string) => {
    setDraft((prev) => (prev.trim() ? prev.trimEnd() + " " + text : text));
    requestAnimationFrame(() => composerInputRef.current?.focus());
  }, []);

  const {
    isRecording,
    liveTranscript,
    error: voiceError,
    startRecording,
    stopRecording,
    cancelRecording,
  } = useVoiceRecorder(handleVoiceCommit);

  const panelRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, loading]);

  const navigate = useNavigate();

  useEffect(() => {
    if (pendingUiAction?.type === "navigate" && pendingUiAction.path) {
      navigate(pendingUiAction.path, { state: pendingUiAction.state });
      clearPendingUiAction();
    }
  }, [pendingUiAction, navigate, clearPendingUiAction]);

  useEffect(() => {
    if (!isTemplateUploadPending && attachedFiles.length > 0) {
      setAttachedFiles([]);
    }
  }, [isTemplateUploadPending, attachedFiles.length]);

  if (!embedded && !isExpanded) return null;
  const showEmpty = messages.length === 0;
  const hour = new Date().getHours();
  const greeting =
    hour >= 5 && hour < 12 ? "Good morning" : hour >= 12 && hour < 18 ? "Good afternoon" : "Good evening";
  return (
    <div
      ref={panelRef}
      style={embedded ? { flex: 1 } : { height: panelHeight, flex: 1 }}
      className="relative flex flex-col bg-white h-full"
      onDragEnter={handlePanelDragEnter}
      onDragLeave={handlePanelDragLeave}
      onDragOver={handlePanelDragOver}
      onDrop={handlePanelDrop}
    >
      {/* Full-panel drag overlay */}
      {isDragOver && (
        <div className="absolute inset-0 z-50 flex items-center justify-center rounded-lg border-2 border-dashed border-blue-400 bg-blue-50/80 pointer-events-none">
          <span className="text-sm font-medium text-blue-600">Drop files here</span>
        </div>
      )}

      {/* Left edge drag handle for width (hidden in embedded mode) */}
      {!embedded && (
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
          className="group absolute inset-y-0 -left-3 w-3 cursor-col-resize flex items-center justify-center z-20"
          style={{ touchAction: "none" }}
          aria-label="Resize width"
          title="Drag to resize"
        >
          {/* Visible grip so users know the edge is draggable */}
          <div className="h-10 w-1 rounded-full bg-gray-300 group-hover:bg-gray-400 transition-colors" />
        </div>
      )}

      {/* Floating close button — side panel only (the full-page chat has the
          sidebar for navigation, no close affordance needed) */}
      {!embedded && (
        <button
          onClick={onClose || toggleExpand}
          className="absolute top-4 right-4 z-20 p-1 rounded-md text-gray-400 bg-white/70 hover:text-gray-600 hover:bg-gray-100 transition-colors"
          aria-label="Close omni-agent"
        >
          <X className="h-4 w-4" />
        </button>
      )}

      {!embedded && <ResizeHandle onResize={setPanelHeight} panelRef={panelRef} />}

      <div
        ref={scrollRef}
        className={
          embedded && showEmpty
            ? "flex-1 flex flex-col items-center justify-end px-4 pb-8 bg-white"
            : `flex-1 overflow-y-auto px-4 space-y-3 bg-white ${embedded ? "pt-10 pb-28" : "pt-10 pb-3"}`
        }
      >
        {showEmpty ? (
          embedded ? (
            // Full-page hero: greeting centered, composer directly below
            <div className="text-3xl font-semibold text-gray-900 tracking-tight text-center">
              {greeting}, Felix
            </div>
          ) : (
            <div className="flex flex-col items-start gap-4 pt-2">
              <div className="text-lg font-semibold text-gray-900 leading-tight">
                Hello!
              </div>
              <div className="text-sm text-gray-600">
                How can I help you today?
              </div>
            </div>
          )
        ) : (
          <>
            {messages.map((msg) => (
              <ChatMessageBubble key={msg.id} message={msg} />
            ))}

            {loading && <ThinkingBubble steps={liveSteps} />}
          </>
        )}
      </div>

      {/* Input bar — on the empty full-page chat it sits centered under the
          greeting; once a conversation starts it floats at the bottom. */}
      <div
        className={
          embedded
            ? showEmpty
              ? "relative mx-auto mt-8 w-1/2 max-w-3xl min-w-[480px] rounded-2xl border border-gray-300 bg-white shadow-lg shadow-gray-900/5 px-3 py-2 space-y-1 z-10"
              : "absolute bottom-4 left-1/2 -translate-x-1/2 w-1/2 max-w-3xl min-w-[480px] rounded-2xl border border-gray-300 bg-white shadow-lg shadow-gray-900/5 px-3 py-2 space-y-1 z-10"
            : "bg-white px-5 pt-2 pb-6 space-y-1"
        }
      >
        {/* Quick actions (side panel only) */}
        {!embedded && (
          <div className="flex flex-wrap justify-center gap-2 pb-2">
            {QUICK_ACTIONS.map((action) => (
              <button
                key={action.id}
                type="button"
                onClick={() => {
                  if (action.route) { navigate(action.route); return; }
                  if (!action.intent) { if (!loading) sendMessage(action.prompt ?? action.label); return; }
                  setPendingIntent(action.intent);
                  // Focus the composer so the user can type immediately
                  requestAnimationFrame(() => composerInputRef.current?.focus());
                }}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs bg-white hover:bg-gray-50 text-gray-700 border border-gray-200 shadow-sm transition-all"
              >
                <action.Icon className="h-3.5 w-3.5 text-[#C5D82E]" />
                <span>{action.label}</span>
              </button>
            ))}
          </div>
        )}

        {/* Attached files preview */}
        <AttachedFileList
          files={isTemplateUploadPending ? templateUploadFiles : attachedFiles}
          onRemove={(id) => {
            if (isTemplateUploadPending && pendingTemplateUploadMessage) {
              removeFileFromConfirmation(pendingTemplateUploadMessage.id, id);
              return;
            }

            const target = attachedFiles.find((f) => f.id === id);
            if (target?.preview) URL.revokeObjectURL(target.preview);
            setAttachedFiles((prev) => prev.filter((f) => f.id !== id));
          }}
        />

        {/* Voice error */}
        {voiceError && !isRecording && (
          <div className="px-1 py-0.5">
            <span className="text-xs text-red-500">{voiceError}</span>
          </div>
        )}

        {embedded ? (
          <div className="flex gap-2 items-start">
            <input
              type="text"
              value={isRecording ? liveTranscript : draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  if (!loading && draft.trim()) {
                    sendMessage(draft.trim());
                    setDraft("");
                    setAttachedFiles([]);
                  }
                }
              }}
              placeholder={isRecording ? "Listening..." : "Ask Omni-Agent..."}
              className="flex-1 text-sm text-black px-3 pt-2 pb-14 bg-transparent border-0 placeholder-gray-400 focus:outline-none"
              readOnly={isRecording}
              disabled={loading && !isRecording}
            />
            {isRecording ? (
              <div className="flex items-center overflow-hidden rounded-lg border border-gray-200">
                <button
                  type="button"
                  onClick={cancelRecording}
                  className="h-9 w-9 flex items-center justify-center text-gray-500 transition-colors hover:bg-gray-100"
                  aria-label="Cancel recording"
                >
                  <X className="h-4 w-4" />
                </button>
                <div className="h-5 w-px bg-gray-200" />
                <button
                  type="button"
                  onClick={stopRecording}
                  className="h-9 w-9 flex items-center justify-center text-gray-700 transition-colors hover:bg-gray-100"
                  aria-label="Use transcript"
                >
                  <Check className="h-4 w-4" />
                </button>
              </div>
            ) : draft.trim() ? (
              <button
                onClick={() => {
                  if (!loading && draft.trim()) {
                    sendMessage(draft.trim());
                    setDraft("");
                    setAttachedFiles([]);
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
                disabled={loading}
                className={`h-9 w-9 flex items-center justify-center rounded-lg transition-colors ${
                  loading
                    ? "bg-gray-200 text-gray-400 cursor-not-allowed"
                    : "bg-indigo-500 text-white hover:bg-indigo-600"
                }`}
                aria-label="Start voice input"
              >
                <Mic className="h-4 w-4" />
              </button>
            )}
          </div>
        ) : (
          // Home-style composer box for the side panel
          <div className="rounded-2xl border border-gray-200 bg-white px-4 pt-3 pb-2.5 flex flex-col">
            {/* Intent badge — set by a quick-action chip; ✕ clears it */}
            {pendingIntent && (
              <div className="flex items-center gap-1.5 mb-2">
                <span className="inline-flex items-center gap-1 rounded-full bg-purple-50 border border-purple-200 px-2.5 py-0.5 text-xs font-medium text-purple-700">
                  {pendingIntent.replace(":", " → ")}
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
            <input
              ref={composerInputRef}
              type="text"
              value={isRecording ? liveTranscript : draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  if (!loading && draft.trim()) {
                    sendMessage(draft.trim());
                    setDraft("");
                    setAttachedFiles([]);
                  }
                }
              }}
              placeholder={isRecording ? "Listening..." : (pendingIntent && (pendingPlaceholder || INTENT_PLACEHOLDERS[pendingIntent])) || "How can I help you today?"}
              className="w-full text-sm text-black bg-transparent border-0 placeholder-gray-400 focus:outline-none min-h-[40px]"
              readOnly={isRecording}
              disabled={loading && !isRecording}
            />
            <div className="flex items-center justify-between mt-2">
              <ChatFileAttach
                files={isTemplateUploadPending ? templateUploadFiles : attachedFiles}
                onFilesChange={(nextFiles) => {
                  if (isTemplateUploadPending) {
                    pushTemplateUploadFiles(nextFiles.slice(0, 1));
                    return;
                  }
                  setAttachedFiles(nextFiles);
                }}
                maxFiles={isTemplateUploadPending ? 1 : MAX_FILES}
                disabled={loading || isRecording}
              />
              {isRecording ? (
                <div className="flex items-center overflow-hidden rounded-full border border-gray-200">
                  <button
                    type="button"
                    onClick={cancelRecording}
                    className="h-9 w-9 flex items-center justify-center text-gray-500 transition-colors hover:bg-gray-100"
                    aria-label="Cancel recording"
                  >
                    <X className="h-4 w-4" />
                  </button>
                  <div className="h-5 w-px bg-gray-200" />
                  <button
                    type="button"
                    onClick={stopRecording}
                    className="h-9 w-9 flex items-center justify-center text-gray-700 transition-colors hover:bg-gray-100"
                    aria-label="Use transcript"
                  >
                    <Check className="h-4 w-4" />
                  </button>
                </div>
              ) : draft.trim() ? (
                <button
                  onClick={() => {
                    if (!loading && draft.trim()) {
                      sendMessage(draft.trim());
                      setDraft("");
                      setAttachedFiles([]);
                    }
                  }}
                  disabled={loading}
                  className="h-9 w-9 flex items-center justify-center rounded-full bg-emerald-400 text-white hover:bg-emerald-500 disabled:bg-gray-200 disabled:text-gray-400 transition-colors shadow-sm"
                  aria-label="Send"
                >
                  {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowUp className="h-4 w-4" strokeWidth={2.5} />}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={startRecording}
                  disabled={loading}
                  className={`h-9 w-9 flex items-center justify-center rounded-full transition-colors shadow-sm ${
                    loading
                      ? "bg-gray-100 text-gray-400 cursor-not-allowed"
                      : "bg-emerald-400 text-white hover:bg-emerald-500"
                  }`}
                  aria-label="Start voice input"
                >
                  <Mic className="h-4 w-4" strokeWidth={2.5} />
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Balance spacer so greeting + composer sit around the vertical center */}
      {embedded && showEmpty && <div className="flex-[1.3] bg-white" />}

      <UnsupportedDocModal />
    </div>
  );
}
