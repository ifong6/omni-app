import { useCallback, useRef } from "react";
import { GripHorizontal } from "lucide-react";

interface ResizeHandleProps {
  onResize: (newHeight: number) => void;
  panelRef: React.RefObject<HTMLDivElement | null>;
}

export function ResizeHandle({ onResize, panelRef }: ResizeHandleProps) {
  const dragging = useRef(false);

  const handleMouseDown = useCallback(
    (e: React.MouseEvent) => {
      e.preventDefault();
      dragging.current = true;

      const startY = e.clientY;
      const startHeight = panelRef.current?.offsetHeight ?? 300;

      const onMove = (ev: MouseEvent) => {
        if (!dragging.current) return;
        // Dragging up → larger panel
        const delta = startY - ev.clientY;
        onResize(startHeight + delta);
      };

      const onUp = () => {
        dragging.current = false;
        document.removeEventListener("mousemove", onMove);
        document.removeEventListener("mouseup", onUp);
      };

      document.addEventListener("mousemove", onMove);
      document.addEventListener("mouseup", onUp);
    },
    [onResize, panelRef]
  );

  return (
    <div
      onMouseDown={handleMouseDown}
      className="flex cursor-row-resize items-center justify-center border-b border-gray-200 py-1 hover:bg-gray-50"
    >
      <GripHorizontal className="h-4 w-4 text-gray-400" />
    </div>
  );
}
