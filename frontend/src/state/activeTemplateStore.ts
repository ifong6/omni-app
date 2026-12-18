import { create } from "zustand";

export interface ActiveTemplate {
  id: string;
  name: string;
  doc_type: string;
  layout_html_path?: string | null;
  fields?: any[];
}

const DEFAULT_PANEL_WIDTH = 975;
const MIN_PANEL_WIDTH = 975;

interface LayoutDelta {
  dx: number;
  dy: number;
}

export interface ChatDocument {
  id: string;
  name: string;
  jsxCode: string;
  docType: string;
  /** Filled values injected into the template as props (schemaDefaults). */
  data?: Record<string, unknown> | null;
  timestamp: number;
}

interface ActiveTemplateState {
  /** The single globally-active template (null = none selected) */
  template: ActiveTemplate | null;
  /** JSX source code for the active template */
  jsxCode: string | null;
  /** HTML layout code for the active template (fallback if no JSX) */
  layoutHtml: string | null;
  /** Whether the preview panel is visible */
  isPanelOpen: boolean;
  /** Panel width in pixels */
  panelWidth: number;
  /** Per-element layout adjustments (data-layout-id → delta) */
  layoutAdjustments: Record<string, LayoutDelta>;
  /** Chat-generated documents */
  chatDocuments: ChatDocument[];
  /** Currently active chat document ID */
  activeChatDocId: string | null;
  /** Which source is actively shown in the panel: library template or chat doc */
  activeSource: 'library' | 'chat';

  setTemplate: (t: ActiveTemplate | null) => void;
  clearTemplate: () => void;
  setJsxCode: (code: string | null) => void;
  setLayoutHtml: (html: string | null) => void;
  openPanel: () => void;
  closePanel: () => void;
  togglePanel: () => void;
  setPanelWidth: (w: number) => void;
  setLayoutAdjustment: (id: string, dx: number, dy: number) => void;
  resetLayoutAdjustments: () => void;
  addChatDocument: (doc: ChatDocument) => void;
  updateChatDocumentData: (id: string, patch: Record<string, unknown>) => void;
  removeChatDocument: (id: string) => void;
  setActiveChatDoc: (id: string) => void;
  setActiveSource: (source: 'library' | 'chat') => void;
}

export const useActiveTemplateStore = create<ActiveTemplateState>((set, get) => ({
  template: null,
  jsxCode: null,
  layoutHtml: null,
  isPanelOpen: false,
  panelWidth: DEFAULT_PANEL_WIDTH,
  layoutAdjustments: {},
  chatDocuments: [],
  activeChatDocId: null,
  activeSource: 'library' as const,

  setTemplate: (t) => set({ template: t }),
  clearTemplate: () => {
    const { chatDocuments } = get();
    if (chatDocuments.length > 0) {
      set({ template: null, jsxCode: null, layoutHtml: null, layoutAdjustments: {}, activeSource: 'chat' });
    } else {
      set({ template: null, jsxCode: null, layoutHtml: null, isPanelOpen: false, layoutAdjustments: {}, activeSource: 'library' });
    }
  },
  setJsxCode: (code) => set({ jsxCode: code }),
  setLayoutHtml: (html) => set({ layoutHtml: html }),
  openPanel: () => set({ isPanelOpen: true }),
  closePanel: () => set({ isPanelOpen: false }),
  togglePanel: () => set({ isPanelOpen: !get().isPanelOpen }),
  setPanelWidth: (w) => {
    const maxW = typeof window !== "undefined" ? window.innerWidth * 0.6 : 800;
    set({ panelWidth: Math.max(MIN_PANEL_WIDTH, Math.min(w, maxW)) });
  },
  setLayoutAdjustment: (id, dx, dy) =>
    set((s) => {
      const next = { ...s.layoutAdjustments };
      if (dx === 0 && dy === 0) {
        delete next[id];
      } else {
        next[id] = { dx, dy };
      }
      return { layoutAdjustments: next };
    }),
  resetLayoutAdjustments: () => set({ layoutAdjustments: {} }),

  addChatDocument: (doc) => {
    const existing = get().chatDocuments;
    const alreadyExists = existing.some((d) => d.id === doc.id);
    const next = alreadyExists
      ? existing.map((d) => (d.id === doc.id ? doc : d))
      : [...existing, doc];
    set({
      chatDocuments: next,
      activeChatDocId: doc.id,
      activeSource: 'chat',
      isPanelOpen: true,
    });
  },

  updateChatDocumentData: (id, patch) => {
    set({
      chatDocuments: get().chatDocuments.map((d) =>
        d.id === id ? { ...d, data: { ...(d.data || {}), ...patch } } : d
      ),
    });
  },

  removeChatDocument: (id) => {
    const { chatDocuments, activeChatDocId, template } = get();
    const next = chatDocuments.filter((d) => d.id !== id);
    let nextActiveId = activeChatDocId === id
      ? (next.length > 0 ? next[next.length - 1].id : null)
      : activeChatDocId;

    if (next.length === 0) {
      if (template) {
        set({ chatDocuments: next, activeChatDocId: null, activeSource: 'library' });
      } else {
        set({ chatDocuments: next, activeChatDocId: null, isPanelOpen: false });
      }
    } else {
      set({ chatDocuments: next, activeChatDocId: nextActiveId });
    }
  },

  setActiveChatDoc: (id) => {
    const exists = get().chatDocuments.some((d) => d.id === id);
    if (!exists) return;
    set({ activeChatDocId: id, activeSource: 'chat', isPanelOpen: true });
  },

  setActiveSource: (source) => set({ activeSource: source }),
}));
