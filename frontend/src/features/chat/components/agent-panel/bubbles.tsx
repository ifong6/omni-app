import { Bot, Check } from "lucide-react";

export function AgentBubble({ text }: { text: string }) {
  return (
    <div className="flex items-start gap-2">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gray-100 text-gray-600">
        <Bot className="h-4 w-4" />
      </div>
      <div className="max-w-[85%] rounded-xl bg-gray-100 px-3.5 py-2.5 text-sm leading-relaxed text-gray-800">
        {text.split("\n").map((line, i) => (
          <p key={i} className={i > 0 ? "mt-1" : ""}>
            {line || " "}
          </p>
        ))}
      </div>
    </div>
  );
}

export function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex flex-row-reverse items-start gap-2">
      <div className="max-w-[75%] rounded-xl bg-[#7B52AE] px-3.5 py-2.5 text-sm leading-relaxed text-white">
        {text}
      </div>
    </div>
  );
}

export function FileAttachmentBubble({
  fileName,
  subtitle,
}: {
  fileName: string;
  subtitle: string;
}) {
  return (
    <div className="flex flex-row-reverse items-start gap-2">
      <div className="flex max-w-[85%] items-center gap-3 rounded-xl border border-gray-200 bg-white px-3.5 py-2.5 shadow-sm">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-green-800 text-[10px] font-bold text-white">
          XLS
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-gray-900">
            {fileName}
          </p>
          <p className="truncate text-xs text-gray-400">{subtitle}</p>
        </div>
      </div>
    </div>
  );
}

export function ToolCallCard({ label, result }: { label: string; result: string }) {
  return (
    <div className="ml-9 flex items-center justify-between gap-2 rounded-lg border border-green-200 bg-green-50 px-3 py-2">
      <div className="flex items-center gap-2">
        <Check className="h-3.5 w-3.5 shrink-0 text-green-500" />
        <span className="font-mono text-xs text-indigo-600">{label}</span>
      </div>
      <span className="text-xs text-gray-500">{result}</span>
    </div>
  );
}
