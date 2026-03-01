import { FileSpreadsheet, X } from "lucide-react";
import type { ReconcileUploadedFile } from "../../types";

interface SpreadsheetFileChipProps {
  file: ReconcileUploadedFile;
  onRemove: () => void;
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function SpreadsheetFileChip({
  file,
  onRemove,
}: SpreadsheetFileChipProps) {
  const hasError = !!file.error;

  return (
    <div
      className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-sm ${
        hasError
          ? "border-red-300 bg-red-50 text-red-700"
          : "border-gray-200 bg-white text-gray-700"
      }`}
    >
      <FileSpreadsheet className="h-4 w-4 shrink-0" />
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium">{file.file.name}</p>
        {hasError ? (
          <p className="truncate text-xs text-red-500">{file.error}</p>
        ) : (
          <p className="text-xs text-gray-400">
            {formatSize(file.file.size)}
          </p>
        )}
      </div>
      <button
        type="button"
        onClick={onRemove}
        className="shrink-0 rounded p-0.5 hover:bg-gray-100"
        aria-label={`Remove ${file.file.name}`}
      >
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}
