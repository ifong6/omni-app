import { useCallback, useRef } from "react";
import { ArrowUp, Check, Loader2, Mic, Paperclip, X } from "lucide-react";
import { useVoiceRecorder } from "../../../../hooks/useVoiceRecorder";
import {
  AttachedFileList,
  ChatFileAttach,
  type AttachedFile,
} from "../../../../components/ChatFileAttach/ChatFileAttach";

interface AgentComposerProps {
  draft: string;
  onDraftChange: (value: string) => void;
  onSend: (text: string) => void;
  /** Disables the textarea and send entirely (scripted phases). */
  disabled?: boolean;
  /** Blocks sending while a request is in flight, textarea stays editable. */
  loading?: boolean;
  placeholder?: string;
  /** Enables the mic button (voice dictation fills the draft). */
  voiceEnabled?: boolean;
  /** Enables the functional paperclip + attachment chips. */
  attachedFiles?: AttachedFile[];
  onFilesChange?: (files: AttachedFile[]) => void;
  maxFiles?: number;
}

/** Reconcile-style composer: rounded box, textarea, paperclip left, purple
 * send arrow (or mic when the draft is empty and voice is enabled). */
export function AgentComposer({
  draft,
  onDraftChange,
  onSend,
  disabled = false,
  loading = false,
  placeholder = "Message Omni-Agent...",
  voiceEnabled = false,
  attachedFiles,
  onFilesChange,
  maxFiles = 5,
}: AgentComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleVoiceCommit = useCallback(
    (text: string) => {
      onDraftChange(draft.trim() ? draft.trimEnd() + " " + text : text);
      requestAnimationFrame(() => textareaRef.current?.focus());
    },
    [draft, onDraftChange]
  );

  const {
    isRecording,
    liveTranscript,
    error: voiceError,
    startRecording,
    stopRecording,
    cancelRecording,
  } = useVoiceRecorder(handleVoiceCommit);

  const canSend = !disabled && !loading && draft.trim().length > 0;
  const attachEnabled = Boolean(onFilesChange);
  const showMic = voiceEnabled && !draft.trim();

  const send = () => {
    if (canSend) onSend(draft);
  };

  return (
    <div className="flex flex-col rounded-2xl border border-gray-200 bg-white px-4 pt-3 pb-2.5 shadow-sm">
      {attachEnabled && attachedFiles && attachedFiles.length > 0 && (
        <AttachedFileList
          files={attachedFiles}
          onRemove={(id) => {
            const target = attachedFiles.find((f) => f.id === id);
            if (target?.preview) URL.revokeObjectURL(target.preview);
            onFilesChange?.(attachedFiles.filter((f) => f.id !== id));
          }}
        />
      )}

      {voiceError && !isRecording && (
        <div className="px-1 pb-0.5">
          <span className="text-xs text-red-500">{voiceError}</span>
        </div>
      )}

      <textarea
        ref={textareaRef}
        rows={1}
        value={isRecording ? liveTranscript : draft}
        onChange={(e) => onDraftChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            send();
          }
        }}
        placeholder={isRecording ? "Listening..." : placeholder}
        readOnly={isRecording}
        disabled={disabled && !isRecording}
        className="min-h-[24px] w-full resize-none bg-transparent text-sm text-gray-900 placeholder:text-gray-400 outline-none disabled:cursor-not-allowed disabled:opacity-50"
      />
      <div className="mt-2 flex items-center justify-between">
        {attachEnabled && attachedFiles && onFilesChange ? (
          <ChatFileAttach
            files={attachedFiles}
            onFilesChange={onFilesChange}
            maxFiles={maxFiles}
            disabled={disabled || isRecording}
          />
        ) : (
          <button
            type="button"
            disabled
            className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-gray-400 disabled:cursor-not-allowed"
            title="Add photos & files"
          >
            <Paperclip className="h-4 w-4" />
          </button>
        )}

        {isRecording ? (
          <div className="flex items-center overflow-hidden rounded-full border border-gray-200">
            <button
              type="button"
              onClick={cancelRecording}
              className="flex h-9 w-9 items-center justify-center text-gray-500 transition-colors hover:bg-gray-100"
              aria-label="Cancel recording"
            >
              <X className="h-4 w-4" />
            </button>
            <div className="h-5 w-px bg-gray-200" />
            <button
              type="button"
              onClick={stopRecording}
              className="flex h-9 w-9 items-center justify-center text-gray-700 transition-colors hover:bg-gray-100"
              aria-label="Use transcript"
            >
              <Check className="h-4 w-4" />
            </button>
          </div>
        ) : showMic ? (
          <button
            type="button"
            onClick={startRecording}
            disabled={disabled || loading}
            className="flex h-9 w-9 items-center justify-center rounded-full bg-[#7B52AE] text-white transition-colors hover:bg-[#6B4599] disabled:cursor-not-allowed disabled:bg-gray-200"
            aria-label="Start voice input"
          >
            <Mic className="h-4 w-4" />
          </button>
        ) : (
          <button
            type="button"
            disabled={!canSend}
            onClick={send}
            className="flex h-9 w-9 items-center justify-center rounded-full bg-[#7B52AE] text-white transition-colors hover:bg-[#6B4599] disabled:cursor-not-allowed disabled:bg-gray-200"
            aria-label="Send"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowUp className="h-4 w-4" />}
          </button>
        )}
      </div>
    </div>
  );
}
