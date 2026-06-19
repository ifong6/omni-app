import { useEffect, useRef, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2, X, MoreHorizontal, Send, Mic, Square } from "lucide-react";
import { useReconcileChatStore } from "../../state/reconcileChatSlice";
import type { AttachedFile as ConfirmationAttachedFile } from "../../types/reconcile-chat";
import { useVoiceRecorder } from "../../../../hooks/useVoiceRecorder";
import { ChatMessageBubble } from "./ChatMessageBubble";
import { ResizeHandle } from "./ResizeHandle";
import { ThinkingBubble } from "./ThinkingBubble";
import { UnsupportedDocModal } from "./UnsupportedDocModal";
import {
  ChatFileAttach,
  AttachedFileList,
  type AttachedFile,
} from "../../../../components/ChatFileAttach/ChatFileAttach";

interface ReconcileChatPanelProps {
  /** When true, fills parent container instead of using fixed height / resize handles */
  embedded?: boolean;
  /** Called when user clicks close — use for navigation in embedded mode */
  onClose?: () => void;
}

export function ReconcileChatPanel({ embedded = false, onClose }: ReconcileChatPanelProps) {
  const {
    messages,
    isExpanded,
    panelHeight,
    panelWidth,
    loading,
    setPanelHeight,
    setPanelWidth,
    toggleExpand,
    sendMessage,
    sendVoiceAudio,
    pendingUiAction,
    clearPendingUiAction,
    attachFilesToConfirmation,
    removeFileFromConfirmation,
  } = useReconcileChatStore();
  const [draft, setDraft] = useState("");
  const [attachedFiles, setAttachedFiles] = useState<AttachedFile[]>([]);
  const [isDragOver, setIsDragOver] = useState(false);
  const dragCounter = useRef(0);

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
          className="absolute inset-y-0 -left-1 w-2 cursor-col-resize"
          style={{ touchAction: "none" }}
          aria-label="Resize width"
        />
      )}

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
          onClick={onClose || toggleExpand}
          className="p-1 rounded-md text-gray-400 hover:text-gray-600 hover:bg-gray-100 transition-colors"
          aria-label="Close omni-agent"
        >
          <X className="h-4 w-4" />
        </button>
        </div>
      </div>

      {!embedded && <ResizeHandle onResize={setPanelHeight} panelRef={panelRef} />}

      <div
        ref={scrollRef}
        className={`flex-1 overflow-y-auto px-4 space-y-3 bg-[#f7f8fb] ${embedded ? "pt-3 pb-28" : "py-3"}`}
      >
        {showEmpty ? (
            <div className="flex flex-col items-start gap-4 pt-2">
              <div className="text-lg font-semibold text-gray-900 leading-tight">
                Hello!
              </div>
              <div className="text-sm text-gray-600">
                How can I help you today?
              </div>
          </div>
        ) : (
          <>
            {messages.map((msg) => (
              <ChatMessageBubble key={msg.id} message={msg} />
            ))}

            {loading && <ThinkingBubble />}
          </>
        )}
      </div>

      {/* Input bar */}
      <div
        className={
          embedded
            ? "absolute bottom-4 left-1/2 -translate-x-1/2 w-1/2 max-w-3xl min-w-[480px] rounded-2xl border border-gray-300 bg-white shadow-lg shadow-gray-900/5 px-3 py-2 space-y-1 z-10"
            : "border-t border-gray-200 bg-white px-3 py-2 space-y-1"
        }
      >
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

        <div className={`flex gap-2 ${embedded ? "items-start" : "items-center"}`}>
          {!embedded && (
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
          )}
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
                  setAttachedFiles([]);
                }
              }
            }}
            placeholder="Ask Omni-Agent..."
            className={
              embedded
                ? "flex-1 text-sm text-black px-3 pt-2 pb-14 bg-transparent border-0 placeholder-gray-400 focus:outline-none"
                : "flex-1 text-sm text-black px-3 py-2 rounded-md border border-gray-300 focus:outline-none focus:ring-2 focus:ring-indigo-100 focus:border-indigo-300"
            }
            disabled={loading || isRecording}
          />
          {draft.trim() ? (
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

      <UnsupportedDocModal />
    </div>
  );
}
