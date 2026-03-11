import { create } from "zustand";

export interface ActiveTemplate {
  id: string;
  name: string;
  doc_type: string;
  layout_html_path?: string | null;
  fields?: any[];
}

const DEFAULT_PANEL_WIDTH = 480;
const MIN_PANEL_WIDTH = 360;

interface ActiveTemplateState {
  /** The single globally-active template (null = none selected) */
  template: ActiveTemplate | null;
  /** JSX source code for the active template */
  jsxCode: string | null;
  /** Whether the preview panel is visible */
  isPanelOpen: boolean;
  /** Panel width in pixels */
  panelWidth: number;

  setTemplate: (t: ActiveTemplate | null) => void;
  clearTemplate: () => void;
  setJsxCode: (code: string | null) => void;
  openPanel: () => void;
  closePanel: () => void;
  togglePanel: () => void;
  setPanelWidth: (w: number) => void;
}

export const useActiveTemplateStore = create<ActiveTemplateState>((set, get) => ({
  template: null,
  jsxCode: null,
  isPanelOpen: false,
  panelWidth: DEFAULT_PANEL_WIDTH,

  setTemplate: (t) => set({ template: t }),
  clearTemplate: () => set({ template: null, jsxCode: null, isPanelOpen: false }),
  setJsxCode: (code) => set({ jsxCode: code }),
  openPanel: () => set({ isPanelOpen: true }),
  closePanel: () => set({ isPanelOpen: false }),
  togglePanel: () => set({ isPanelOpen: !get().isPanelOpen }),
  setPanelWidth: (w) => {
    const maxW = typeof window !== "undefined" ? window.innerWidth * 0.6 : 800;
    set({ panelWidth: Math.max(MIN_PANEL_WIDTH, Math.min(w, maxW)) });
  },
}));
