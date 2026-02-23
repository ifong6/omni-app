import { useEffect, useRef } from "react";
import { Loader2 } from "lucide-react";
import { useReconcileChatStore } from "../../state/reconcileChatSlice";
import { ChatMessageBubble } from "./ChatMessageBubble";
import { ResizeHandle } from "./ResizeHandle";

export function ReconcileChatPanel() {
  const { messages, isExpanded, panelHeight, loading, setPanelHeight } =
    useReconcileChatStore();
  const panelRef = useRef<HTMLDivElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, loading]);

  if (!isExpanded || messages.length === 0) return null;

  return (
    <div
      ref={panelRef}
      style={{ height: panelHeight }}
      className="flex flex-col border-t border-gray-200 bg-white"
    >
      <ResizeHandle onResize={setPanelHeight} panelRef={panelRef} />

      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto px-4 py-3 space-y-3"
      >
        {messages.map((msg) => (
          <ChatMessageBubble key={msg.id} message={msg} />
        ))}

        {loading && (
          <div className="flex items-center gap-2 text-sm text-gray-400">
            <Loader2 className="h-4 w-4 animate-spin" />
            Agent is thinking...
          </div>
        )}
      </div>
    </div>
  );
}
