import { Bot } from "lucide-react";

export function ThinkingBubble() {
  return (
    <div className="flex items-start gap-2">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gray-100 text-gray-600">
        <Bot className="h-4 w-4" />
      </div>

      <div className="rounded-xl bg-gray-100 px-3.5 py-2.5">
        <div className="flex items-center gap-1">
          <span className="h-1.5 w-1.5 rounded-full bg-gray-400 animate-[pulse-dot_1.4s_ease-in-out_infinite]" />
          <span className="h-1.5 w-1.5 rounded-full bg-gray-400 animate-[pulse-dot_1.4s_ease-in-out_0.2s_infinite]" />
          <span className="h-1.5 w-1.5 rounded-full bg-gray-400 animate-[pulse-dot_1.4s_ease-in-out_0.4s_infinite]" />
        </div>
        <style>{`
          @keyframes pulse-dot {
            0%, 80%, 100% { opacity: 0.3; transform: scale(1); }
            40% { opacity: 1; transform: scale(1.3); }
          }
        `}</style>
      </div>
    </div>
  );
}
