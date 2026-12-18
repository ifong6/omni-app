import { Bot, User, Check, AlertCircle } from "lucide-react";
import { StepsSummary } from "./StepsSummary";
import type { ChatMessage } from "../types";
import { ConfirmationBubble } from "./ConfirmationBubble";
import { NumberingConfirmationBubble } from "./NumberingConfirmationBubble";
import { TemplatePipelineProgressBubble } from "./TemplatePipelineProgressBubble";
import { DocumentCard } from "./DocumentCard";
import { useChatStore } from "../state/chatSlice";

interface ChatMessageBubbleProps {
  message: ChatMessage;
}

export function ChatMessageBubble({ message }: ChatMessageBubbleProps) {
  const armAction = useChatStore((s) => s.armAction);
  const pendingIntent = useChatStore((s) => s.pendingIntent);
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
          isUser ? "bg-[#F5F4F9] text-[#7B52AE]" : "bg-gray-100 text-gray-600"
        }`}
      >
        {isUser ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </div>

      <div
        className={`max-w-[75%] rounded-xl px-3.5 py-2.5 text-sm leading-relaxed ${
          isUser
            ? "bg-[#7B52AE] text-white"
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
        {!isUser && message.steps && message.steps.length > 0 && (
          <StepsSummary steps={message.steps} />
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
        {!isUser && message.suggestedActions && message.suggestedActions.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {message.suggestedActions.map((action) => {
              const armed = !!action.intent && action.intent === pendingIntent;
              return (
                <button
                  key={action.id}
                  type="button"
                  onClick={() => action.intent && armAction(action.intent, action.placeholder)}
                  className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                    armed ? "bg-[#7B52AE] text-white" : "bg-[#7B52AE]/10 text-[#7B52AE] hover:bg-[#7B52AE]/20"
                  }`}
                >
                  {action.label}
                </button>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
