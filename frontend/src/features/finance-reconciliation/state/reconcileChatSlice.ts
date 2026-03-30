import { create } from "zustand";
import type { ChatMessage } from "../types";
import { callAgentOrchestrator, callFinanceDirect } from "../../../services/agentOrchestratorService";
import { callVoiceAgentAudioTurn } from "../../../services/voiceAgentService";

interface UiAction {
  type: string;
  path: string;
  state?: Record<string, unknown>;
}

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
}

const DEFAULT_PANEL_HEIGHT = Math.round(window.innerHeight * 0.4); // ~40vh
const MIN_PANEL_HEIGHT = 240;
const MAX_PANEL_HEIGHT_RATIO = 0.7;

const DEFAULT_PANEL_WIDTH = 360;
const MIN_PANEL_WIDTH = 300;
const MAX_PANEL_WIDTH_RATIO = 0.35; // max 35% of viewport

let _msgCounter = 0;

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

        set({
          messages: [...get().messages, agentMsg],
          loading: false,
          pendingUiAction: response.ui_action || null,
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

        set({
          messages: nextMessages,
          loading: false,
          pendingUiAction: response.ui_action || null,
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
