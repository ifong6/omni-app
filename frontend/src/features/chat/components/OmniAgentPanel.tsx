import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useChatStore } from "../state/chatSlice";
import type { AttachedFile as ConfirmationAttachedFile } from "../types/chat";
import { ChatMessageBubble } from "./ChatMessageBubble";
import { ThinkingBubble } from "./ThinkingBubble";
import { UnsupportedDocModal } from "./UnsupportedDocModal";
import { AgentPanelShell } from "./agent-panel/AgentPanelShell";
import { AgentComposer } from "./agent-panel/AgentComposer";
import type { AttachedFile } from "../../../components/ChatFileAttach/ChatFileAttach";

const MAX_FILES = 5;
const MAX_SIZE_MB = 10;
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];

/** The global Omni-Agent conversation in the shared floating-card design.
 * Toggled by the purple launcher; backed by the single useChatStore thread. */
export function OmniAgentPanel() {
  const {
    messages,
    loading,
    liveSteps,
    sendMessage,
    setExpanded,
    startNewConversation,
    pendingUiAction,
    clearPendingUiAction,
    attachFilesToConfirmation,
    removeFileFromConfirmation,
  } = useChatStore();

  const [draft, setDraft] = useState("");
  const [attachedFiles, setAttachedFiles] = useState<AttachedFile[]>([]);
  const [isDragOver, setIsDragOver] = useState(false);
  const dragCounter = useRef(0);
  const listRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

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

  const dragProps = {
    onDragEnter: (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      dragCounter.current++;
      setIsDragOver(true);
    },
    onDragLeave: (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      dragCounter.current--;
      if (dragCounter.current === 0) setIsDragOver(false);
    },
    onDragOver: (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
    },
    onDrop: (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      setIsDragOver(false);
      dragCounter.current = 0;
      addDroppedFiles(e.dataTransfer.files);
    },
  };

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
  }, [messages, loading]);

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

  const handleSend = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;
    sendMessage(trimmed);
    setDraft("");
    setAttachedFiles([]);
  };

  const showEmpty = messages.length === 0;

  return (
    <AgentPanelShell
      listRef={listRef}
      onNew={startNewConversation}
      onClose={() => setExpanded(false)}
      dragProps={dragProps}
      isDragOver={isDragOver}
      composer={
        <AgentComposer
          draft={draft}
          onDraftChange={setDraft}
          onSend={handleSend}
          loading={loading}
          placeholder="Message Omni-Agent..."
          voiceEnabled
          attachedFiles={isTemplateUploadPending ? templateUploadFiles : attachedFiles}
          onFilesChange={(nextFiles) => {
            if (isTemplateUploadPending) {
              pushTemplateUploadFiles(nextFiles.slice(0, 1));
              return;
            }
            setAttachedFiles(nextFiles);
          }}
          maxFiles={isTemplateUploadPending ? 1 : MAX_FILES}
        />
      }
    >
      {showEmpty ? (
        <div className="flex flex-col items-start gap-1 pt-2">
          <div className="text-lg font-semibold leading-tight text-gray-900">Hello!</div>
          <div className="text-sm text-gray-600">How can I help you today?</div>
        </div>
      ) : (
        <>
          {messages.map((msg) => (
            <ChatMessageBubble key={msg.id} message={msg} />
          ))}
          {loading && <ThinkingBubble steps={liveSteps} />}
        </>
      )}

      <UnsupportedDocModal />
    </AgentPanelShell>
  );
}
