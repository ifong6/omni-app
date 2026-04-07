import { create } from "zustand";
import type { ChatMessage, AttachedFile, UiAction } from "../types";
import { callAgentOrchestrator, callFinanceDirect } from "../../../services/agentOrchestratorService";
import { callVoiceAgentAudioTurn } from "../../../services/voiceAgentService";
import { supabase } from "../../../auth/supabaseClient";
import { FLASK_API_BASE_URL } from "../../../utils/flaskApiBase";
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

async function getResponseErrorMessage(response: Response, fallbackMessage: string): Promise<string> {
  const contentType = response.headers.get("content-type") || "";

  if (contentType.includes("application/json")) {
    try {
      const payload = await response.json();
      if (payload && typeof payload.error === "string" && payload.error.trim()) {
        return payload.error;
      }
    } catch {
      // Fall through to text parse
    }
  }

  try {
    const text = await response.text();
    if (text.trim()) return text.trim();
  } catch {
    // Ignore and use fallback below
  }

  return fallbackMessage;
}

async function runTemplateUploadDetection(file: File): Promise<Record<string, unknown>> {
  const sessionResult = await supabase.auth.getSession();
  const userId = sessionResult?.data?.session?.user?.id;
  if (!userId) {
    throw new Error("User session is required to create a template.");
  }

  const formData = new FormData();
  formData.append("file", file);
  formData.append("user_id", userId);
  formData.append("template_name", file.name);
  formData.append("service_line", "design");

  const response = await fetch(`${FLASK_API_BASE_URL}/api/extract/template-v3/detect-numbering`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    const errorMessage = await getResponseErrorMessage(
      response,
      `Template detection failed (${response.status})`
    );
    throw new Error(errorMessage);
  }

  return response.json();
}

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

        const inProgressMsg: ChatMessage = {
          id: `msg-${++_msgCounter}`,
          role: "agent",
          content: "Received. I am analyzing your document and starting template creation.",
          timestamp: Date.now(),
        };
        set({
          messages: [...currentMessages, inProgressMsg],
          loading: true,
        });

        void (async () => {
          try {
            const detection = await runTemplateUploadDetection(attached[0].file);
            const messagesAfterDetection = get().messages.map((msg) =>
              msg.id === messageId
                ? { ...msg, confirmationStatus: "confirmed" as const }
                : msg
            );
            const followUp: ChatMessage = {
              id: `msg-${++_msgCounter}`,
              role: "agent",
              content:
                "Document analysis complete. Opening the template workflow for numbering confirmation.",
              timestamp: Date.now(),
            };
            set({
              messages: [...messagesAfterDetection, followUp],
              loading: false,
              pendingUiAction: {
                type: "navigate",
                path: "/library",
                state: { templateCreateDetection: detection },
              },
            });
          } catch (error: any) {
            const errorMsg: ChatMessage = {
              id: `msg-${++_msgCounter}`,
              role: "agent",
              content: `Template analysis failed: ${error?.message || "Unknown error"}`,
              timestamp: Date.now(),
            };
            set({
              messages: [...get().messages, errorMsg],
              loading: false,
            });
          }
        })();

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

        const updatedMessages = [...get().messages, agentMsg];

        if (response.ui_action && !shouldInjectFallbackTemplate) {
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

