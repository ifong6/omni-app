import { useCallback, useRef, useState } from "react";
import { Upload } from "lucide-react";
import type { ReconcileSlotRole, ReconcileUploadedFile } from "../../types";
import { SPREADSHEET_INPUT_ACCEPT } from "../../types";
import { SpreadsheetFileChip } from "./SpreadsheetFileChip";

interface ReconcileDropZoneProps {
  role: ReconcileSlotRole;
  label: string;
  hint: string;
  files: ReconcileUploadedFile[];
  maxFiles: number;
  onDrop: (role: ReconcileSlotRole, files: File[]) => void;
  onRemove: (role: ReconcileSlotRole, fileId: string) => void;
}

export function ReconcileDropZone({
  role,
  label,
  hint,
  files,
  maxFiles,
  onDrop,
  onRemove,
}: ReconcileDropZoneProps) {
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(true);
  }, []);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
  }, []);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragOver(false);
      const droppedFiles = Array.from(e.dataTransfer.files);
      if (droppedFiles.length > 0) onDrop(role, droppedFiles);
    },
    [role, onDrop]
  );

  const handleInputChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const selected = Array.from(e.target.files ?? []);
      if (selected.length > 0) onDrop(role, selected);
      // Reset so the same file can be re-selected
      e.target.value = "";
    },
    [role, onDrop]
  );

  const hasFiles = files.length > 0;

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between">
        <h3 className="text-sm font-semibold text-gray-700">{label}</h3>
        <span className="text-xs text-gray-400">
          {files.filter((f) => !f.error).length}/{maxFiles}
        </span>
      </div>

      <div
        role="button"
        tabIndex={0}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") inputRef.current?.click();
        }}
        className={`flex min-h-[120px] cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed transition-colors ${
          dragOver
            ? "border-blue-400 bg-blue-50"
            : hasFiles
              ? "border-gray-200 bg-gray-50/50"
              : "border-gray-300 bg-white hover:border-gray-400"
        }`}
      >
        {!hasFiles && (
          <div className="flex flex-col items-center gap-1.5 p-4 text-center">
            <Upload className="h-6 w-6 text-gray-400" />
            <p className="text-sm text-gray-500">
              Drag & drop or{" "}
              <span className="font-medium text-blue-600">browse</span>
            </p>
            <p className="text-xs text-gray-400">{hint}</p>
          </div>
        )}

        {hasFiles && (
          <div
            className="flex w-full flex-col gap-1.5 p-3"
            onClick={(e) => e.stopPropagation()}
          >
            {files.map((f) => (
              <SpreadsheetFileChip
                key={f.id}
                file={f}
                onRemove={() => onRemove(role, f.id)}
              />
            ))}
            {files.filter((f) => !f.error).length < maxFiles && (
              <button
                type="button"
                onClick={() => inputRef.current?.click()}
                className="mt-1 rounded-lg border border-dashed border-gray-300 py-1.5 text-xs text-gray-500 hover:border-gray-400 hover:text-gray-600"
              >
                + Add more
              </button>
            )}
          </div>
        )}
      </div>

      <input
        ref={inputRef}
        type="file"
        accept={SPREADSHEET_INPUT_ACCEPT}
        multiple={maxFiles > 1}
        className="hidden"
        onChange={handleInputChange}
      />
    </div>
  );
}
