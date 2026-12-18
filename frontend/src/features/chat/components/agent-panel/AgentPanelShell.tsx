import { X } from "lucide-react";
import type { ReactNode, RefObject } from "react";

interface AgentPanelShellProps {
  /** Scrollable message list content. */
  children: ReactNode;
  /** Composer rendered below the message list. */
  composer: ReactNode;
  /** Ref to the scrollable message container (for auto-scroll). */
  listRef?: RefObject<HTMLDivElement | null>;
  onNew: () => void;
  /** Renders an X button in the header (global toggleable mode). */
  onClose?: () => void;
  /** Drag-and-drop handlers applied to the whole card (optional). */
  dragProps?: {
    onDragEnter: (e: React.DragEvent) => void;
    onDragLeave: (e: React.DragEvent) => void;
    onDragOver: (e: React.DragEvent) => void;
    onDrop: (e: React.DragEvent) => void;
  };
  /** Shows a full-card drop overlay while a drag is hovering. */
  isDragOver?: boolean;
}

/** The one chat-panel look used across the app: floating rounded card with an
 * "Omni-Agent" header, scrollable message area, and a composer slot. */
export function AgentPanelShell({
  children,
  composer,
  listRef,
  onNew,
  onClose,
  dragProps,
  isDragOver = false,
}: AgentPanelShellProps) {
  return (
    <div
      className="relative my-4 mr-4 flex h-[calc(100%-2rem)] w-[400px] shrink-0 flex-col overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-md"
      {...dragProps}
    >
      {isDragOver && (
        <div className="pointer-events-none absolute inset-0 z-50 flex items-center justify-center rounded-2xl border-2 border-dashed border-[#7B52AE] bg-[#F5F4F9]/80">
          <span className="text-sm font-medium text-[#7B52AE]">Drop files here</span>
        </div>
      )}

      <div className="flex items-center justify-between border-b border-gray-100 px-4 py-3">
        <h2 className="text-sm font-semibold text-gray-900">Omni-Agent</h2>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={onNew}
            className="rounded-lg px-2 py-1 text-xs font-medium text-gray-500 hover:bg-gray-100"
          >
            + New
          </button>
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
              aria-label="Close Omni-Agent"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      <div ref={listRef} className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
        {children}
      </div>

      <div className="border-t border-gray-100 px-4 py-3">{composer}</div>
    </div>
  );
}
