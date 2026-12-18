import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import type {
  AgentStep,
  ChatMessage,
  AttachedFile,
  UiAction,
  PipelineBubbleState,
  PipelineStepState,
  NumberingBubbleData,
} from "../types";
import { callAgentOrchestrator, callFinanceDirect, sendHumanFeedback, resetSession } from "../../../services/agentOrchestratorService";
import { callVoiceAgentAudioTurn } from "../../../services/voiceAgentService";
import { FLASK_API_BASE_URL } from "../../../utils/flaskApiBase";
import { STEP_PHASE_MAP, resolvePhase } from "../../../hooks/useTemplateJob";
import { useActiveTemplateStore } from "../../../state/activeTemplateStore";
import { getActiveFinanceContext } from "../../../state/financeContextStore";

export interface TemplatePipelineState {
  status:
    | "idle"
    | "detecting"
    | "awaiting_numbering"
    | "running"
    | "completed"
    | "failed";
  batchId: string | null;
  jobId: string | null;
  sourceMessageId: string | null;
  numberingMessageId: string | null;
  progressMessageId: string | null;
  chatDocumentId: string | null;
  docType: string | null;
  templateName: string | null;
  /** Final JSX from the pipeline result endpoint (kept for Save). */
  jsxCode: string | null;
  /** Final schema from the pipeline result endpoint (kept for Save). */
  schema: Record<string, unknown> | null;
  saveStatus: "idle" | "saving" | "saved" | "error";
  saveError: string | null;
  error: string | null;
}

/**
 * State for the "unsupported document" modal. Shown when the backend rejects
 * an uploaded file at the detection stage (HTTP 400) because it is not one of
 * the supported document types (Invoice, Quotation, Purchase Order, Receipt).
 */
export interface UnsupportedDocModalState {
  open: boolean;
  fileName: string | null;
  /** Raw rejection detail from the backend, shown as secondary context. */
  reason: string | null;
  /** The upload bubble that triggered detection, so retry/cancel can target it. */
  sourceMessageId: string | null;
}

interface ChatState {
  messages: ChatMessage[];
  isExpanded: boolean;
  panelHeight: number;
  panelWidth: number;
  loading: boolean;
  /** Progress step labels streamed by the backend for the in-flight request (last = current). */
  liveSteps: AgentStep[];
  pendingIntent: string | null;
  /** Composer hint for the armed intent (e.g. "Which one? Type 1, 1,3, 1-3 or all"). */
  pendingPlaceholder: string | null;
  /** True after an interrupted (clarifier) response — next sendMessage routes to a resume endpoint. */
  isWaitingForFeedback: boolean;
  /** Which graph to resume when waiting: 'finance' (pendingIntent path) or 'orchestrator' (plain chat). */
  resumeVia: 'finance' | 'orchestrator' | null;
  pendingUiAction: UiAction | null;
  templatePipeline: TemplatePipelineState;
  unsupportedDocModal: UnsupportedDocModalState;

  sendMessage: (text: string) => Promise<void>;
  sendVoiceAudio: (audioBlob: Blob) => Promise<void>;
  /** "+ New": clears the conversation and starts a fresh backend session. */
  startNewConversation: () => void;
  toggleExpand: () => void;
  setExpanded: (value: boolean) => void;
  setPanelHeight: (h: number) => void;
  setPanelWidth: (w: number) => void;
  setPendingIntent: (intent: string | null) => void;
  /** Arm an action chip from under a reply: next send goes to /agent/finance with `intent`. */
  armAction: (intent: string, placeholder?: string | null) => void;
  setIsWaitingForFeedback: (value: boolean) => void;
  clearPendingUiAction: () => void;
  confirmAction: (messageId: string, userId?: string) => void;
  cancelAction: (messageId: string) => void;
  attachFilesToConfirmation: (messageId: string, files: AttachedFile[], replace?: boolean) => void;
  removeFileFromConfirmation: (messageId: string, fileId: string) => void;
  startTemplatePipeline: (messageId: string, userId?: string) => void;
  confirmNumbering: (numberingMsgId: string, templateName: string) => void;
  cancelNumbering: (numberingMsgId: string) => void;
  approvePipelineResult: () => Promise<void>;
  discardPipelineResult: () => void;
  resetTemplatePipeline: () => void;
  /** Re-upload path: reopen the upload box so the user can attach a new file. */
  retryTemplateUpload: () => void;
  /** Quit path: dismiss the modal and cancel the template creation flow. */
  cancelUnsupportedDocUpload: () => void;
}

const INITIAL_TEMPLATE_PIPELINE: TemplatePipelineState = {
  status: "idle",
  batchId: null,
  jobId: null,
  sourceMessageId: null,
  numberingMessageId: null,
  progressMessageId: null,
  chatDocumentId: null,
  docType: null,
  templateName: null,
  jsxCode: null,
  schema: null,
  saveStatus: "idle",
  saveError: null,
  error: null,
};

const INITIAL_UNSUPPORTED_DOC_MODAL: UnsupportedDocModalState = {
  open: false,
  fileName: null,
  reason: null,
  sourceMessageId: null,
};

const DEFAULT_PANEL_HEIGHT = Math.round(window.innerHeight * 0.4); // ~40vh
const MIN_PANEL_HEIGHT = 240;
const MAX_PANEL_HEIGHT_RATIO = 0.7;

const DEFAULT_PANEL_WIDTH = 360;
const MIN_PANEL_WIDTH = 300;
const MAX_PANEL_WIDTH_RATIO = 0.35; // max 35% of viewport

let _msgCounter = 0;
const isNavigateAction = (uiAction?: UiAction | null) =>
  Boolean(uiAction && uiAction.type === "navigate" && uiAction.path);
const isTemplateUploadAction = (uiAction?: UiAction | null) =>
  Boolean(uiAction && uiAction.type === "template_upload");

export const useChatStore = create<ChatState>()(
  persist(
    (set, get) => ({
    messages: [],
    isExpanded: false,
    panelHeight: DEFAULT_PANEL_HEIGHT,
    panelWidth: DEFAULT_PANEL_WIDTH,
    loading: false,
    liveSteps: [],
    pendingIntent: null,
    pendingPlaceholder: null,
    isWaitingForFeedback: false,
    resumeVia: null,
    pendingUiAction: null,
    templatePipeline: INITIAL_TEMPLATE_PIPELINE,
    unsupportedDocModal: INITIAL_UNSUPPORTED_DOC_MODAL,

    setPendingIntent: (intent) => set({ pendingIntent: intent, pendingPlaceholder: null }),
    armAction: (intent, placeholder = null) => set({ pendingIntent: intent, pendingPlaceholder: placeholder }),
    setIsWaitingForFeedback: (value) => set({ isWaitingForFeedback: value }),
    clearPendingUiAction: () => set({ pendingUiAction: null }),
    resetTemplatePipeline: () => set({ templatePipeline: INITIAL_TEMPLATE_PIPELINE }),

    retryTemplateUpload: () => {
      const { sourceMessageId } = get().unsupportedDocModal;
      // Reopen the upload box: reset the source bubble to pending and clear its
      // attachment so the user can attach a new document and run detection again.
      const messages = get().messages.map((msg) =>
        msg.id === sourceMessageId
          ? { ...msg, confirmationStatus: "pending" as const, attachedFiles: [] }
          : msg
      );
      set({
        messages,
        unsupportedDocModal: INITIAL_UNSUPPORTED_DOC_MODAL,
        templatePipeline: INITIAL_TEMPLATE_PIPELINE,
        loading: false,
      });
    },

    cancelUnsupportedDocUpload: () => {
      const { sourceMessageId } = get().unsupportedDocModal;
      const messages = get().messages.map((msg) =>
        msg.id === sourceMessageId
          ? { ...msg, confirmationStatus: "cancelled" as const, attachedFiles: [] }
          : msg
      );
      const cancelMsg: ChatMessage = {
        id: `msg-${++_msgCounter}`,
        role: "agent",
        content:
          "Template creation cancelled. Upload a supported document (Invoice, Quotation, Purchase Order, or Receipt) whenever you're ready.",
        timestamp: Date.now(),
      };
      set({
        messages: [...messages, cancelMsg],
        unsupportedDocModal: INITIAL_UNSUPPORTED_DOC_MODAL,
        templatePipeline: INITIAL_TEMPLATE_PIPELINE,
        loading: false,
      });
    },

    confirmAction: (messageId, userId) => {
      const currentMessages = get().messages;
      const targetMessage = currentMessages.find((msg) => msg.id === messageId);
      if (!targetMessage) return;

      if (isTemplateUploadAction(targetMessage.uiAction)) {
        // Delegate to the dedicated template pipeline action.
        get().startTemplatePipeline(messageId, userId);
        return;
      }

      const messages = get().messages.map((msg) =>
        msg.id === messageId
          ? { ...msg, confirmationStatus: "confirmed" as const }
          : msg
      );
      const confirmed = messages.find((m) => m.id === messageId);
      const followUp: ChatMessage = {
        id: `msg-${++_msgCounter}`,
        role: "agent",
        content: confirmed?.attachedFiles?.length
          ? `Confirmed. Proceeding with ${confirmed.attachedFiles.length} file(s) attached.`
          : "Confirmed. Proceeding now.",
        timestamp: Date.now(),
      };
      const nextPendingUiAction =
        confirmed && isNavigateAction(confirmed.uiAction) ? confirmed.uiAction : null;
      set({
        messages: [...messages, followUp],
        pendingUiAction: nextPendingUiAction,
      });
    },

    startTemplatePipeline: (messageId, userId) => {
      const currentMessages = get().messages;
      const targetMessage = currentMessages.find((msg) => msg.id === messageId);
      if (!targetMessage) return;

      const attached = targetMessage.attachedFiles || [];
      if (attached.length !== 1) {
        const validationMsg: ChatMessage = {
          id: `msg-${++_msgCounter}`,
          role: "agent",
          content:
            attached.length === 0
              ? "Please attach one document first, then click Analyze & Create."
              : "Please keep only one attachment for template creation.",
          timestamp: Date.now(),
        };
        set({ messages: [...currentMessages, validationMsg] });
        return;
      }

      // Mark the upload bubble as confirmed.
      const messagesAfterConfirm = currentMessages.map((msg) =>
        msg.id === messageId
          ? { ...msg, confirmationStatus: "confirmed" as const }
          : msg
      );
      set({
        messages: messagesAfterConfirm,
        templatePipeline: {
          ...INITIAL_TEMPLATE_PIPELINE,
          status: "detecting",
          sourceMessageId: messageId,
        },
      });

      // Fire-and-forget: run detection then push numbering bubble.
      _detectAndPromptNumbering(get, set, attached[0], userId);
    },

    confirmNumbering: (numberingMsgId, templateName) => {
      const messages = get().messages;
      const numberingMsg = messages.find((m) => m.id === numberingMsgId);
      if (!numberingMsg || !numberingMsg.numberingData) return;
      if (numberingMsg.numberingData.status !== "pending") return;

      // Mark the numbering bubble as confirmed and store the edited name.
      const updatedMessages = messages.map((msg) =>
        msg.id === numberingMsgId && msg.numberingData
          ? {
              ...msg,
              numberingData: {
                ...msg.numberingData,
                status: "confirmed" as const,
                suggestedName: templateName,
              },
            }
          : msg
      );
      set({ messages: updatedMessages });

      _runPipelineAfterNumbering(get, set, numberingMsgId, templateName);
    },

    cancelNumbering: (numberingMsgId) => {
      const messages = get().messages.map((msg) =>
        msg.id === numberingMsgId && msg.numberingData
          ? {
              ...msg,
              numberingData: {
                ...msg.numberingData,
                status: "cancelled" as const,
              },
            }
          : msg
      );
      const cancelMsg: ChatMessage = {
        id: `msg-${++_msgCounter}`,
        role: "agent",
        content: "Template creation cancelled.",
        timestamp: Date.now(),
      };
      set({
        messages: [...messages, cancelMsg],
        templatePipeline: INITIAL_TEMPLATE_PIPELINE,
        loading: false,
      });
    },

    approvePipelineResult: async () => {
      const pipeline = get().templatePipeline;
      if (
        pipeline.status !== "completed" ||
        !pipeline.jsxCode ||
        !pipeline.templateName ||
        !pipeline.docType
      ) {
        return;
      }
      if (pipeline.saveStatus === "saving" || pipeline.saveStatus === "saved") {
        return;
      }

      set({
        templatePipeline: {
          ...pipeline,
          saveStatus: "saving",
          saveError: null,
        },
      });

      try {
        const res = await fetch(
          `${FLASK_API_BASE_URL}/api/extract/template-v3/confirm-save`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              jsx: pipeline.jsxCode,
              schema: pipeline.schema || null,
              doc_type: pipeline.docType,
              template_name: pipeline.templateName,
            }),
          }
        );
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.error || `Save failed (${res.status})`);
        }

        const savedMsg: ChatMessage = {
          id: `msg-${++_msgCounter}`,
          role: "agent",
          content: `Saved "${pipeline.templateName}" to your template library.`,
          timestamp: Date.now(),
        };
        set({
          messages: [...get().messages, savedMsg],
          templatePipeline: {
            ...get().templatePipeline,
            saveStatus: "saved",
            saveError: null,
          },
        });
      } catch (error: any) {
        const errMsg = error?.message || "Unknown error";
        set({
          templatePipeline: {
            ...get().templatePipeline,
            saveStatus: "error",
            saveError: errMsg,
          },
        });
      }
    },

    discardPipelineResult: () => {
      const pipeline = get().templatePipeline;
      if (pipeline.chatDocumentId) {
        try {
          useActiveTemplateStore
            .getState()
            .removeChatDocument(pipeline.chatDocumentId);
        } catch {
          // Non-fatal: panel may already be closed.
        }
      }
      const discardMsg: ChatMessage = {
        id: `msg-${++_msgCounter}`,
        role: "agent",
        content: "Template discarded.",
        timestamp: Date.now(),
      };
      set({
        messages: [...get().messages, discardMsg],
        templatePipeline: INITIAL_TEMPLATE_PIPELINE,
      });
    },

    cancelAction: (messageId) => {
      const messages = get().messages.map((msg) =>
        msg.id === messageId
          ? { ...msg, confirmationStatus: "cancelled" as const, attachedFiles: [] }
          : msg
      );
      const followUp: ChatMessage = {
        id: `msg-${++_msgCounter}`,
        role: "agent",
        content: "No problem, let me know if you need anything else.",
        timestamp: Date.now(),
      };
      set({ messages: [...messages, followUp] });
    },

    attachFilesToConfirmation: (messageId, files, replace = false) => {
      set({
        messages: get().messages.map((msg) =>
          msg.id === messageId
            ? {
                ...msg,
                attachedFiles: replace ? files : [...(msg.attachedFiles || []), ...files],
              }
            : msg
        ),
      });
    },

    removeFileFromConfirmation: (messageId, fileId) => {
      set({
        messages: get().messages.map((msg) =>
          msg.id === messageId
            ? {
                ...msg,
                attachedFiles: (msg.attachedFiles || []).filter(
                  (f) => f.id !== fileId
                ),
              }
            : msg
        ),
      });
    },

    sendMessage: async (text) => {
      const userMsg: ChatMessage = {
        id: `msg-${++_msgCounter}`,
        role: "user",
        content: text,
        timestamp: Date.now(),
      };

      set({
        messages: [...get().messages, userMsg],
        loading: true,
        liveSteps: [],
        isExpanded: true,
      });
      // Streamed progress: each backend step label is appended as it arrives.
      const onStep = ({ label, icon }: { label: string; icon?: string }) => {
        const steps = get().liveSteps;
        if (steps[steps.length - 1]?.label !== label)
          set({ liveSteps: [...steps, { label, icon: icon || "dot" }] });
      };

      const intent = get().pendingIntent;
      let waitingForFeedback = get().isWaitingForFeedback;
      const resumeVia = get().resumeVia;

      try {
        // Routing:
        // - pendingIntent → direct finance call (can interrupt in the finance graph).
        // - isWaitingForFeedback → resume the interrupted graph (finance or orchestrator).
        // - otherwise → fresh orchestrator call.
        let response;
        if (intent) {
          response = await callFinanceDirect(text, intent, onStep);
        } else if (waitingForFeedback) {
          try {
            response = await sendHumanFeedback(text, resumeVia || 'orchestrator', onStep);
          } catch (resumeErr) {
            // Stale interrupt state — e.g. the backend restarted or the flow
            // expired, so there's nothing to resume. Recover transparently by
            // clearing the waiting flags and sending as a fresh request instead
            // of surfacing "No interrupted flow found" to the user.
            console.warn('[chat] resume failed, retrying as a fresh request', resumeErr);
            waitingForFeedback = false;
            set({ isWaitingForFeedback: false, resumeVia: null, liveSteps: [] });
            response = await callAgentOrchestrator(text, getActiveFinanceContext(), onStep);
          }
        } else {
          response = await callAgentOrchestrator(text, getActiveFinanceContext(), onStep);
        }

        const agentMsg: ChatMessage = {
          id: `msg-${++_msgCounter}`,
          role: "agent",
          content: typeof response.message === 'string' ? response.message : JSON.stringify(response.message),
          timestamp: Date.now(),
          steps: get().liveSteps.length ? [...get().liveSteps] : undefined,
          suggestedActions: response.suggested_actions?.length ? response.suggested_actions : undefined,
        };

        // Attach generated document to chat; open happens on explicit user click.
        if (response.attached_document) {
          const doc = response.attached_document;
          agentMsg.attachedDocument = {
            id: doc.id,
            name: doc.name,
            jsxCode: doc.jsx_code,
            docType: doc.doc_type,
            data: doc.data || null,
          };
        }

        // When a confirmation bubble follows, it already displays the message text
        // with action buttons — skip the separate agent message to avoid duplicates.
        const hasConfirmation = Boolean(response.ui_action);
        const updatedMessages = hasConfirmation
          ? [...get().messages]
          : [...get().messages, agentMsg];

        if (hasConfirmation) {
          updatedMessages.push({
            id: `msg-${++_msgCounter}`,
            role: "confirmation",
            content: agentMsg.content,
            timestamp: Date.now(),
            confirmationStatus: "pending",
            uiAction: response.ui_action,
            attachedFiles: [],
          });
        }

        // Track interrupt state so the next reply resumes the correct graph.
        // The finance-direct (pendingIntent) path CAN interrupt in the finance graph,
        // so it must set the waiting flag too — with resumeVia='finance'.
        const stillWaiting = response.needsHumanFeedback === true;
        let nextResumeVia: 'finance' | 'orchestrator' | null = null;
        if (stillWaiting) {
          if (intent) nextResumeVia = 'finance';
          else if (waitingForFeedback) nextResumeVia = resumeVia; // multi-round: keep target
          else nextResumeVia = 'orchestrator';
        }

        set({
          messages: updatedMessages,
          loading: false,
          liveSteps: [],
          isWaitingForFeedback: stillWaiting,
          resumeVia: nextResumeVia,
        });
      } catch (error: any) {
        const errorMsg: ChatMessage = {
          id: `msg-${++_msgCounter}`,
          role: "agent",
          content: `Error: ${error.message || 'Failed to communicate with main agent'}`,
          timestamp: Date.now(),
        };
        set({
          messages: [...get().messages, errorMsg],
          loading: false,
          liveSteps: [],
        });
      } finally {
        if (intent) {
          set({ pendingIntent: null, pendingPlaceholder: null });
        }
      }
    },

    sendVoiceAudio: async (audioBlob) => {
      set({
        loading: true,
        isExpanded: true,
      });

      try {
        const response = await callVoiceAgentAudioTurn(audioBlob);
        const nextMessages = [...get().messages];
        const transcript = (response.transcript || "").trim();
        const message = (response.message || "").trim();

        if (!transcript && !message) {
          set({ loading: false });
          return;
        }

        if (transcript) {
          nextMessages.push({
            id: `msg-${++_msgCounter}`,
            role: "user",
            content: transcript,
            timestamp: Date.now(),
          });
        }

        if (message) {
          nextMessages.push({
            id: `msg-${++_msgCounter}`,
            role: "agent",
            content: message,
            timestamp: Date.now(),
          });
        }

        // Handle voice confirm/cancel on the most recent pending confirmation
        if (response.voice_confirm || response.voice_cancel) {
          const pendingIdx = nextMessages.findLastIndex(
            (m: ChatMessage) => m.role === "confirmation" && m.confirmationStatus === "pending"
          );
          if (pendingIdx !== -1) {
            const pending = nextMessages[pendingIdx];
            if (response.voice_confirm) {
              nextMessages[pendingIdx] = { ...pending, confirmationStatus: "confirmed" as const };
              nextMessages.push({
                id: `msg-${++_msgCounter}`,
                role: "agent",
                content: "Confirmed. Proceeding now.",
                timestamp: Date.now(),
              });
              set({
                messages: nextMessages,
                loading: false,
                pendingUiAction: isNavigateAction(pending.uiAction) ? pending.uiAction : null,
              });
              return;
            } else {
              nextMessages[pendingIdx] = { ...pending, confirmationStatus: "cancelled" as const, attachedFiles: [] };
              nextMessages.push({
                id: `msg-${++_msgCounter}`,
                role: "agent",
                content: "No problem, let me know if you need anything else.",
                timestamp: Date.now(),
              });
              set({ messages: nextMessages, loading: false });
              return;
            }
          }
        }

        if (response.ui_action) {
          // Remove the preceding agent message to avoid duplicate text —
          // the confirmation bubble already displays the content.
          const lastIdx = nextMessages.length - 1;
          if (lastIdx >= 0 && nextMessages[lastIdx].role === "agent") {
            nextMessages.pop();
          }
          nextMessages.push({
            id: `msg-${++_msgCounter}`,
            role: "confirmation",
            content: response.message || "Would you like to proceed?",
            timestamp: Date.now(),
            confirmationStatus: "pending",
            uiAction: response.ui_action,
            attachedFiles: [],
          });
        }

        set({
          messages: nextMessages,
          loading: false,
        });
      } catch (error: any) {
        const errorMsg: ChatMessage = {
          id: `msg-${++_msgCounter}`,
          role: "agent",
          content: `Error: ${error.message || "Failed to communicate with voice agent"}`,
          timestamp: Date.now(),
        };
        set({
          messages: [...get().messages, errorMsg],
          loading: false,
        });
      }
    },

    startNewConversation: () => {
      resetSession();
      set({
        messages: [],
        loading: false,
        pendingIntent: null,
        pendingPlaceholder: null,
        isWaitingForFeedback: false,
        resumeVia: null,
        pendingUiAction: null,
        templatePipeline: INITIAL_TEMPLATE_PIPELINE,
        unsupportedDocModal: INITIAL_UNSUPPORTED_DOC_MODAL,
      });
    },

    toggleExpand: () => set({ isExpanded: !get().isExpanded }),

    setExpanded: (value) => set({ isExpanded: value }),

    setPanelHeight: (h) => {
      const maxH = Math.round(window.innerHeight * MAX_PANEL_HEIGHT_RATIO);
      set({ panelHeight: Math.max(MIN_PANEL_HEIGHT, Math.min(h, maxH)) });
    },

    setPanelWidth: (w) => {
      const maxW = Math.round(window.innerWidth * MAX_PANEL_WIDTH_RATIO);
      set({ panelWidth: Math.max(MIN_PANEL_WIDTH, Math.min(w, maxW)) });
    },
  }),
    {
      name: "chat-layout",
      storage: createJSONStorage(() => sessionStorage),
      // NOTE: isWaitingForFeedback/resumeVia are deliberately NOT persisted.
      // They track a live backend interrupt tied to the in-memory session_id
      // (which is regenerated on reload), so persisting them would route the
      // next message to a resume endpoint for a flow that no longer exists.
      partialize: (state) => ({
        isExpanded: state.isExpanded,
        panelHeight: state.panelHeight,
        panelWidth: state.panelWidth,
      }),
    },
  )
);

// ── Template pipeline helpers (module-scope, fire-and-forget) ──

const PIPELINE_POLL_INTERVAL = 3000;
const PIPELINE_MAX_POLLS = 300; // ~15 minutes

type GetFn = () => ChatState;
type SetFn = (partial: Partial<ChatState>) => void;

/** 4 high-level steps shown in the Claude-style checklist bubble. */
const PIPELINE_STEPS: ReadonlyArray<{ key: string; label: string }> = [
  { key: "analyze", label: "Analyze document" },
  { key: "validate", label: "Validate output" },
  { key: "convert", label: "Convert to template" },
  { key: "finalize", label: "Finalize template" },
];

/** Map STEP_PHASE_MAP phase number → bubble step key. */
function phaseToStepKey(phase: number): string {
  if (phase <= 1) return "analyze";       // 0 (preprocess) + 1 (parsing/merge)
  if (phase === 2) return "validate";     // validate/diagnose/refine/revalidate
  if (phase === 3) return "convert";      // templatize
  return "finalize";                       // 4 (layout_editor folded) / 5 (final_output) / 6 (done)
}

function _initialPipelineBubble(): PipelineBubbleState {
  const now = Date.now();
  return {
    overallProgress: 0,
    currentDetail: "Preparing to process your document",
    steps: PIPELINE_STEPS.map((step, idx) => ({
      key: step.key,
      label: step.label,
      status: idx === 0 ? "active" : "pending",
      elapsedSec: 0,
    })),
    status: "running",
    startedAt: now,
  };
}

function _sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Pull a human-readable rejection reason out of the /detect 400 payload.
 * The backend returns { error, errors?: [{ filename, error }] }.
 */
function _extractDetectionRejectionReason(err: unknown): string {
  const payload = (err ?? {}) as { error?: string; errors?: Array<{ error?: string }> };
  const fileErrors = Array.isArray(payload.errors) ? payload.errors : [];
  if (fileErrors.length > 0 && fileErrors[0]?.error) {
    return fileErrors[0].error as string;
  }
  return payload.error || "The document type could not be recognized.";
}

/** Mutate the pipelineState on a given pipeline_progress message. */
function _updatePipelineBubble(
  get: GetFn,
  set: SetFn,
  msgId: string,
  patch: (prev: PipelineBubbleState) => PipelineBubbleState,
) {
  set({
    messages: get().messages.map((msg) => {
      if (msg.id !== msgId || !msg.pipelineState) return msg;
      return { ...msg, pipelineState: patch(msg.pipelineState) };
    }),
  });
}

/** Compute updated steps based on the active step key. */
function _advanceSteps(
  prevSteps: PipelineStepState[],
  activeKey: string,
  startedAt: number,
): PipelineStepState[] {
  const elapsedTotalSec = Math.max(0, Math.round((Date.now() - startedAt) / 1000));
  const activeIdx = PIPELINE_STEPS.findIndex((s) => s.key === activeKey);
  if (activeIdx === -1) return prevSteps;

  return prevSteps.map((step, idx) => {
    if (idx < activeIdx) {
      return { ...step, status: "done" as const };
    }
    if (idx === activeIdx) {
      return {
        ...step,
        status: "active" as const,
        elapsedSec: elapsedTotalSec,
      };
    }
    return { ...step, status: "pending" as const, elapsedSec: 0 };
  });
}

async function _detectAndPromptNumbering(
  get: GetFn,
  set: SetFn,
  attachedFile: AttachedFile,
  userId?: string,
) {
  set({ loading: true });

  try {
    const formData = new FormData();
    formData.append("files[]", attachedFile.file);
    if (userId) formData.append("user_id", userId);
    formData.append("batch", "true");
    formData.append("template_source_index", "0");

    const detectRes = await fetch(`${FLASK_API_BASE_URL}/api/upload/detect`, {
      method: "POST",
      body: formData,
    });
    if (!detectRes.ok) {
      const err = await detectRes.json().catch(() => ({}));
      // A 400 at the detect stage means the document was rejected because it is
      // not a supported type (Invoice/Quotation/Purchase Order/Receipt). Surface
      // this via a modal so the user can re-upload or quit — not an inline error.
      if (detectRes.status === 400) {
        set({
          loading: false,
          unsupportedDocModal: {
            open: true,
            fileName: attachedFile.name,
            reason: _extractDetectionRejectionReason(err),
            sourceMessageId: get().templatePipeline.sourceMessageId,
          },
          templatePipeline: INITIAL_TEMPLATE_PIPELINE,
        });
        return;
      }
      throw new Error(err.error || `Detection failed (${detectRes.status})`);
    }

    const detectData = await detectRes.json();
    const batchId = detectData.batch_id;
    const sourceJob = detectData.jobs?.[0];
    if (!batchId || !sourceJob) throw new Error("Invalid detection response");

    const numberingMsgId = `msg-${++_msgCounter}`;
    const numberingData: NumberingBubbleData = {
      jobId: sourceJob.job_id,
      batchId,
      detectedNumbering: sourceJob.detected_numbering ?? null,
      suggestedName:
        sourceJob.suggested_template_name ||
        attachedFile.name.replace(/\.[^/.]+$/, ""),
      detectedDocType: sourceJob.detected_doc_type || "unknown",
      status: "pending",
      fileName: attachedFile.name,
    };

    const numberingMsg: ChatMessage = {
      id: numberingMsgId,
      role: "numbering_confirm",
      content: "Confirm the detected numbering and template name.",
      timestamp: Date.now(),
      numberingData,
    };

    set({
      messages: [...get().messages, numberingMsg],
      loading: false,
      templatePipeline: {
        ...get().templatePipeline,
        status: "awaiting_numbering",
        batchId,
        jobId: sourceJob.job_id,
        numberingMessageId: numberingMsgId,
        docType: sourceJob.detected_doc_type || null,
        templateName: numberingData.suggestedName,
      },
    });
  } catch (error: any) {
    const errMsg: ChatMessage = {
      id: `msg-${++_msgCounter}`,
      role: "agent",
      content: `Template creation failed: ${error.message || "Unknown error"}`,
      timestamp: Date.now(),
    };
    set({
      messages: [...get().messages, errMsg],
      loading: false,
      templatePipeline: {
        ...INITIAL_TEMPLATE_PIPELINE,
        status: "failed",
        error: error.message || "Unknown error",
      },
    });
  }
}

async function _runPipelineAfterNumbering(
  get: GetFn,
  set: SetFn,
  numberingMsgId: string,
  templateName: string,
) {
  const numberingMsg = get().messages.find((m) => m.id === numberingMsgId);
  const numberingData = numberingMsg?.numberingData;
  if (!numberingData) return;

  const { batchId, jobId, detectedNumbering } = numberingData;

  // Push the live progress bubble.
  const progressMsgId = `msg-${++_msgCounter}`;
  const progressMsg: ChatMessage = {
    id: progressMsgId,
    role: "pipeline_progress",
    content: "Creating your template...",
    timestamp: Date.now(),
    pipelineState: _initialPipelineBubble(),
  };

  set({
    messages: [...get().messages, progressMsg],
    loading: true,
    templatePipeline: {
      ...get().templatePipeline,
      status: "running",
      progressMessageId: progressMsgId,
      templateName,
    },
  });

  try {
    const numberingValue = detectedNumbering
      ? Object.values(detectedNumbering)[0] || null
      : null;

    const completeRes = await fetch(`${FLASK_API_BASE_URL}/api/upload/complete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        batch_id: batchId,
        jobs: [
          {
            job_id: jobId,
            template_name: templateName,
            numbering: numberingValue,
          },
        ],
      }),
    });
    if (!completeRes.ok) {
      const err = await completeRes.json().catch(() => ({}));
      throw new Error(err.error || `Pipeline launch failed (${completeRes.status})`);
    }

    await _pollPipelineStatus(get, set, progressMsgId, batchId!, jobId!);
  } catch (error: any) {
    _updatePipelineBubble(get, set, progressMsgId, (prev) => ({
      ...prev,
      status: "failed",
      error: error.message || "Unknown error",
      currentDetail: `Failed: ${error.message || "Unknown error"}`,
      steps: prev.steps.map((s) =>
        s.status === "active" ? { ...s, status: "failed" as const } : s
      ),
    }));
    set({
      loading: false,
      templatePipeline: {
        ...get().templatePipeline,
        status: "failed",
        error: error.message || "Unknown error",
      },
    });
  }
}

async function _pollPipelineStatus(
  get: GetFn,
  set: SetFn,
  progressMsgId: string,
  batchId: string,
  jobId: string,
) {
  let pollCount = 0;

  while (pollCount < PIPELINE_MAX_POLLS) {
    await _sleep(PIPELINE_POLL_INTERVAL);
    pollCount++;

    try {
      const res = await fetch(
        `${FLASK_API_BASE_URL}/api/upload/status/${encodeURIComponent(batchId)}`
      );
      if (!res.ok) {
        if (res.status === 404) throw new Error("Pipeline job not found.");
        continue;
      }

      const data = await res.json();
      const jobStatus = data.jobs?.[0];
      const currentStep = jobStatus?.current_step || "";

      const phaseInfo = resolvePhase(data.status, currentStep);
      const stepKey = phaseToStepKey(phaseInfo.phase);
      const stepPct = STEP_PHASE_MAP[currentStep]?.pct ?? phaseInfo.pct ?? 0;

      _updatePipelineBubble(get, set, progressMsgId, (prev) => ({
        ...prev,
        overallProgress: stepPct,
        currentDetail: phaseInfo.detail || prev.currentDetail,
        steps: _advanceSteps(prev.steps, stepKey, prev.startedAt),
      }));

      if (data.status === "completed" || data.status === "completed_with_errors") {
        await _fetchAndAttachResult(get, set, progressMsgId, jobId);
        return;
      }

      if (data.status === "failed") {
        const errMsg = data.error || jobStatus?.error || "Pipeline failed.";
        throw new Error(errMsg);
      }
    } catch (err: any) {
      // Network errors (TypeError: Failed to fetch) — retry silently
      if (err instanceof TypeError) continue;
      // All other errors (pipeline failures, 404s) — propagate
      throw err;
    }
  }

  throw new Error("Pipeline timed out after 15 minutes.");
}

async function _fetchAndAttachResult(
  get: GetFn,
  set: SetFn,
  progressMsgId: string,
  jobId: string,
) {
  // Mark all steps done + 100% on the bubble.
  _updatePipelineBubble(get, set, progressMsgId, (prev) => ({
    ...prev,
    overallProgress: 100,
    status: "completed",
    currentDetail: "Template ready",
    steps: prev.steps.map((s) => ({ ...s, status: "done" as const })),
  }));

  try {
    const res = await fetch(
      `${FLASK_API_BASE_URL}/api/templates/jobs/${encodeURIComponent(jobId)}/result`
    );
    if (res.ok) {
      const data = await res.json();
      if (data.jsx) {
        const chatDocId = `template-${jobId}`;
        const templateName =
          data.template_name || data.publish_info?.template_name || "Template Preview";
        const docType =
          data.doc_type || data.publish_info?.doc_type || "quotation";

        const docMsg: ChatMessage = {
          id: `msg-${++_msgCounter}`,
          role: "agent",
          content: "Your template is ready! Review it on the right and save when you're happy.",
          timestamp: Date.now(),
          attachedDocument: {
            id: chatDocId,
            name: templateName,
            jsxCode: data.jsx,
            docType,
          },
        };

        // Open the right preview panel automatically.
        try {
          useActiveTemplateStore.getState().addChatDocument({
            id: chatDocId,
            name: templateName,
            jsxCode: data.jsx,
            docType,
            timestamp: Date.now(),
          });
        } catch {
          // Non-fatal — chat still has the DocumentCard fallback.
        }

        set({
          messages: [...get().messages, docMsg],
          loading: false,
          pendingUiAction: null,
          templatePipeline: {
            ...get().templatePipeline,
            status: "completed",
            chatDocumentId: chatDocId,
            templateName,
            docType,
            jsxCode: data.jsx,
            schema: data.schema || null,
            saveStatus: "idle",
            saveError: null,
          },
        });
        return;
      }
    }
  } catch {
    // Non-fatal: template was saved to library even if preview fetch fails
  }

  set({
    loading: false,
    pendingUiAction: null,
    templatePipeline: { ...get().templatePipeline, status: "completed" },
  });
}

export {
  MIN_PANEL_HEIGHT,
  MAX_PANEL_HEIGHT_RATIO,
  MIN_PANEL_WIDTH,
  MAX_PANEL_WIDTH_RATIO,
};

