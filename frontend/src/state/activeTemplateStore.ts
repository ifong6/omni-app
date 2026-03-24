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

interface ActiveTemplateState {
  /** The single globally-active template (null = none selected) */
  template: ActiveTemplate | null;
  /** JSX source code for the active template */
  jsxCode: string | null;
  /** Whether the preview panel is visible */
  isPanelOpen: boolean;
  /** Panel width in pixels */
  panelWidth: number;
  /** Per-element layout adjustments (data-layout-id → delta) */
  layoutAdjustments: Record<string, LayoutDelta>;

  setTemplate: (t: ActiveTemplate | null) => void;
  clearTemplate: () => void;
  setJsxCode: (code: string | null) => void;
  openPanel: () => void;
  closePanel: () => void;
  togglePanel: () => void;
  setPanelWidth: (w: number) => void;
  setLayoutAdjustment: (id: string, dx: number, dy: number) => void;
  resetLayoutAdjustments: () => void;
}

export const useActiveTemplateStore = create<ActiveTemplateState>((set, get) => ({
  template: null,
  jsxCode: null,
  isPanelOpen: false,
  panelWidth: DEFAULT_PANEL_WIDTH,
  layoutAdjustments: {},

  setTemplate: (t) => set({ template: t }),
  clearTemplate: () => set({ template: null, jsxCode: null, isPanelOpen: false, layoutAdjustments: {} }),
  setJsxCode: (code) => set({ jsxCode: code }),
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
}));
