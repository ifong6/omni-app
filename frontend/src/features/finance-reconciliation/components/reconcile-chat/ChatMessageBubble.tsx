import { Bot, User, Check, AlertCircle } from "lucide-react";
import type { ChatMessage } from "../../types";
import { ConfirmationBubble } from "./ConfirmationBubble";
import { NumberingConfirmationBubble } from "./NumberingConfirmationBubble";
import { TemplatePipelineProgressBubble } from "./TemplatePipelineProgressBubble";
import { DocumentCard } from "./DocumentCard";

interface ChatMessageBubbleProps {
  message: ChatMessage;
}

export function ChatMessageBubble({ message }: ChatMessageBubbleProps) {
  if (message.role === "confirmation") {
    return <ConfirmationBubble message={message} />;
  }
  if (message.role === "numbering_confirm") {
    return <NumberingConfirmationBubble message={message} />;
  }
  if (message.role === "pipeline_progress") {
    return <TemplatePipelineProgressBubble message={message} />;
  }

  const isUser = message.role === "user";

  return (
    <div
      className={`flex items-start gap-2 ${isUser ? "flex-row-reverse" : "flex-row"}`}
    >
      <div
        className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${
          isUser ? "bg-blue-100 text-blue-600" : "bg-gray-100 text-gray-600"
        }`}
      >
        {isUser ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </div>

      <div
        className={`max-w-[75%] rounded-xl px-3.5 py-2.5 text-sm leading-relaxed ${
          isUser
            ? "bg-blue-600 text-white"
            : "bg-gray-100 text-gray-800"
        }`}
      >
        {message.pipelineStatus && (
          <div className="flex items-center gap-1.5 mb-1">
            {message.pipelineStatus === "running" && (
              <span className="inline-block h-2 w-2 rounded-full bg-purple-500 animate-pulse" />
            )}
            {message.pipelineStatus === "completed" && (
              <Check className="h-3.5 w-3.5 text-green-500" />
            )}
            {message.pipelineStatus === "failed" && (
              <AlertCircle className="h-3.5 w-3.5 text-red-500" />
            )}
          </div>
        )}
        {message.content.split("\n").map((line, i) => (
          <p key={i} className={i > 0 ? "mt-1" : ""}>
            {line}
          </p>
        ))}
        {message.attachedDocument && (
          <DocumentCard
            document={message.attachedDocument}
            timestamp={message.timestamp}
          />
        )}
      </div>
    </div>
  );
}
