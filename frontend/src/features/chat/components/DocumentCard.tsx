import { FileText, ExternalLink } from "lucide-react";
import type { AttachedDocument } from "../types";
import { useActiveTemplateStore } from "../../../state/activeTemplateStore";

interface DocumentCardProps {
  document: AttachedDocument;
  timestamp: number;
}

export function DocumentCard({ document, timestamp }: DocumentCardProps) {
  const { addChatDocument } = useActiveTemplateStore();

  const handleOpen = () => {
    // Always upsert with this card's payload: a re-rendered doc (e.g. after
    // adding a line item) keeps the same id, so re-activating the cached copy
    // would show stale data. addChatDocument replaces the existing entry by id.
    addChatDocument({
      id: document.id,
      name: document.name,
      jsxCode: document.jsxCode,
      docType: document.docType,
      data: document.data || null,
      timestamp,
    });
  };

  const timeAgo = getRelativeTime(timestamp);

  return (
    <div className="mt-2 rounded-lg border border-gray-200 bg-white p-3 max-w-[280px]">
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-violet-50">
          <FileText className="h-5 w-5 text-violet-600" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-gray-900 truncate">
            {document.name}
          </p>
          <p className="text-xs text-gray-500 mt-0.5">
            {document.docType} · {timeAgo}
          </p>
        </div>
      </div>
      <button
        type="button"
        onClick={handleOpen}
        className="mt-2.5 flex w-full items-center justify-center gap-1.5 rounded-md bg-gray-50 px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-100 transition-colors"
      >
        <ExternalLink className="h-3.5 w-3.5" />
        Open Preview
      </button>
    </div>
  );
}

function getRelativeTime(timestamp: number): string {
  const diff = Date.now() - timestamp;
  const seconds = Math.floor(diff / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}
