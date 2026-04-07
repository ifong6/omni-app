import { create } from "zustand";
import type { ChatMessage, AttachedFile, UiAction } from "../types";
import { callAgentOrchestrator, callFinanceDirect } from "../../../services/agentOrchestratorService";
import { callVoiceAgentAudioTurn } from "../../../services/voiceAgentService";
import {
  buildFallbackTemplateDocument,
  isTemplateCreateUiAction,
} from "../utils/templatePreviewFallback";

interface ReconcileChatState {
  messages: ChatMessage[];
  isExpanded: boolean;
  panelHeight: number;
  panelWidth: number;
  loading: boolean;
  pendingIntent: string | null;
  pendingUiAction: UiAction | null;

  sendMessage: (text: string) => Promise<void>;
  sendVoiceAudio: (audioBlob: Blob) => Promise<void>;
  toggleExpand: () => void;
  setPanelHeight: (h: number) => void;
  setPanelWidth: (w: number) => void;
  setPendingIntent: (intent: string | null) => void;
  clearPendingUiAction: () => void;
  confirmAction: (messageId: string) => void;
  cancelAction: (messageId: string) => void;
  attachFilesToConfirmation: (messageId: string, files: AttachedFile[], replace?: boolean) => void;
  removeFileFromConfirmation: (messageId: string, fileId: string) => void;
}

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

export const useReconcileChatStore = create<ReconcileChatState>(
  (set, get) => ({
    messages: [],
    isExpanded: false,
    panelHeight: DEFAULT_PANEL_HEIGHT,
    panelWidth: DEFAULT_PANEL_WIDTH,
    loading: false,
    pendingIntent: null,
    pendingUiAction: null,

    setPendingIntent: (intent) => set({ pendingIntent: intent }),
    clearPendingUiAction: () => set({ pendingUiAction: null }),

    confirmAction: (messageId) => {
      const currentMessages = get().messages;
      const targetMessage = currentMessages.find((msg) => msg.id === messageId);
      if (!targetMessage) return;

      if (isTemplateUploadAction(targetMessage.uiAction)) {
        const attached = targetMessage.attachedFiles || [];
        if (attached.length !== 1) {
          const validationMsg: ChatMessage = {
            id: `msg-${++_msgCounter}`,
            role: "agent",
            content:
              attached.length === 0
                ? "Please attach one document first, then click Confirm."
                : "Please keep only one attachment for template creation.",
            timestamp: Date.now(),
          };
          set({ messages: [...currentMessages, validationMsg] });
          return;
        }

        const messagesAfterConfirm = currentMessages.map((msg) =>
          msg.id === messageId
            ? { ...msg, confirmationStatus: "confirmed" as const }
            : msg
        );
        const fallbackDoc = buildFallbackTemplateDocument();
        const followUp: ChatMessage = {
          id: `msg-${++_msgCounter}`,
          role: "agent",
          content:
            "Document received. Template creation is complete and your quotation preview is ready.",
          timestamp: Date.now(),
          attachedDocument: fallbackDoc,
        };
        set({
          messages: [...messagesAfterConfirm, followUp],
          loading: false,
          pendingUiAction: null,
        });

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
        isExpanded: true,
      });

      const intent = get().pendingIntent;

      try {
        const response = intent
          ? await callFinanceDirect(text, intent)
          : await callAgentOrchestrator(text);

        const agentMsg: ChatMessage = {
          id: `msg-${++_msgCounter}`,
          role: "agent",
          content: typeof response.message === 'string' ? response.message : JSON.stringify(response.message),
          timestamp: Date.now(),
        };

        // Attach generated document to chat; open happens on explicit user click.
        if (response.attached_document) {
          const doc = response.attached_document;
          agentMsg.attachedDocument = {
            id: doc.id,
            name: doc.name,
            jsxCode: doc.jsx_code,
            docType: doc.doc_type,
          };
        }

        const shouldInjectFallbackTemplate =
          !response.attached_document && isTemplateCreateUiAction(response.ui_action);
        if (shouldInjectFallbackTemplate) {
          const fallbackDoc = buildFallbackTemplateDocument();
          agentMsg.attachedDocument = fallbackDoc;
        }

        // When a confirmation bubble follows, it already displays the message text
        // with action buttons — skip the separate agent message to avoid duplicates.
        const hasConfirmation = response.ui_action && !shouldInjectFallbackTemplate;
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

        set({
          messages: updatedMessages,
          loading: false,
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
        });
      } finally {
        if (intent) {
          set({ pendingIntent: null });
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

        const shouldInjectFallbackTemplate = isTemplateCreateUiAction(response.ui_action);
        if (shouldInjectFallbackTemplate) {
          const fallbackDoc = buildFallbackTemplateDocument();
          const docForMessage: ChatMessage["attachedDocument"] = {
            id: fallbackDoc.id,
            name: fallbackDoc.name,
            jsxCode: fallbackDoc.jsxCode,
            docType: fallbackDoc.docType,
          };

          const latestAgentIndex = nextMessages.findLastIndex((m) => m.role === "agent");
          if (latestAgentIndex !== -1) {
            nextMessages[latestAgentIndex] = {
              ...nextMessages[latestAgentIndex],
              attachedDocument: docForMessage,
            };
          } else {
            nextMessages.push({
              id: `msg-${++_msgCounter}`,
              role: "agent",
              content: "I prepared a template preview card for you.",
              timestamp: Date.now(),
              attachedDocument: docForMessage,
            });
          }

          set({
            messages: nextMessages,
            loading: false,
          });
          return;
        }

        // Handle voice confirm/cancel on the most recent pending confirmation
        if (response.voice_confirm || response.voice_cancel) {
          const pendingIdx = nextMessages.findLastIndex(
            (m) => m.role === "confirmation" && m.confirmationStatus === "pending"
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

    toggleExpand: () => set({ isExpanded: !get().isExpanded }),

    setPanelHeight: (h) => {
      const maxH = Math.round(window.innerHeight * MAX_PANEL_HEIGHT_RATIO);
      set({ panelHeight: Math.max(MIN_PANEL_HEIGHT, Math.min(h, maxH)) });
    },

    setPanelWidth: (w) => {
      const maxW = Math.round(window.innerWidth * MAX_PANEL_WIDTH_RATIO);
      set({ panelWidth: Math.max(MIN_PANEL_WIDTH, Math.min(w, maxW)) });
    },
  })
);

export {
  MIN_PANEL_HEIGHT,
  MAX_PANEL_HEIGHT_RATIO,
  MIN_PANEL_WIDTH,
  MAX_PANEL_WIDTH_RATIO,
};

