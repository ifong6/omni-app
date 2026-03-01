import { useRef, useState, useCallback } from "react";
import { Paperclip, X, FileText, Image } from "lucide-react";

export interface AttachedFile {
  id: string;
  file: File;
  preview?: string; // object URL for images
}

interface ChatFileAttachProps {
  files: AttachedFile[];
  onFilesChange: (files: AttachedFile[]) => void;
  accept?: string;
  maxFiles?: number;
  maxSizeMB?: number;
  disabled?: boolean;
}

const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];

function isImageFile(file: File) {
  return IMAGE_TYPES.includes(file.type);
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function ChatFileAttach({
  files,
  onFilesChange,
  accept = "image/*,.pdf,.doc,.docx,.xls,.xlsx,.csv,.txt",
  maxFiles = 5,
  maxSizeMB = 10,
  disabled = false,
}: ChatFileAttachProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragOver, setIsDragOver] = useState(false);
  const dragCounter = useRef(0);

  const addFiles = useCallback(
    (incoming: FileList | null) => {
      if (!incoming || incoming.length === 0) return;

      const maxBytes = maxSizeMB * 1024 * 1024;
      const remaining = maxFiles - files.length;
      if (remaining <= 0) return;

      const newFiles: AttachedFile[] = [];

      for (const file of Array.from(incoming).slice(0, remaining)) {
        if (file.size > maxBytes) continue;

        const attached: AttachedFile = {
          id: `${file.name}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          file,
        };

        if (isImageFile(file)) {
          attached.preview = URL.createObjectURL(file);
        }

        newFiles.push(attached);
      }

      if (newFiles.length > 0) {
        onFilesChange([...files, ...newFiles]);
      }
    },
    [files, onFilesChange, maxFiles, maxSizeMB]
  );

  const removeFile = useCallback(
    (id: string) => {
      const target = files.find((f) => f.id === id);
      if (target?.preview) URL.revokeObjectURL(target.preview);
      onFilesChange(files.filter((f) => f.id !== id));
    },
    [files, onFilesChange]
  );

  const handleClick = () => {
    if (!disabled) inputRef.current?.click();
  };

  // ── Drag & drop handlers ──
  const handleDragEnter = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      dragCounter.current++;
      if (!disabled) setIsDragOver(true);
    },
    [disabled]
  );

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter.current--;
    if (dragCounter.current === 0) setIsDragOver(false);
  }, []);

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  }, []);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      setIsDragOver(false);
      dragCounter.current = 0;
      if (!disabled) addFiles(e.dataTransfer.files);
    },
    [disabled, addFiles]
  );

  return (
    <div
      onDragEnter={handleDragEnter}
      onDragLeave={handleDragLeave}
      onDragOver={handleDragOver}
      onDrop={handleDrop}
      className="relative"
    >
      {/* Hidden file input */}
      <input
        ref={inputRef}
        type="file"
        multiple
        accept={accept}
        className="hidden"
        disabled={disabled}
        onChange={(e) => {
          addFiles(e.target.files);
          if (inputRef.current) inputRef.current.value = "";
        }}
      />

      {/* Trigger button */}
      <button
        type="button"
        onClick={handleClick}
        disabled={disabled || files.length >= maxFiles}
        className={`flex items-center gap-1.5 rounded-lg px-2 py-1 transition-colors
          ${
            disabled || files.length >= maxFiles
              ? "text-gray-300 cursor-not-allowed"
              : "text-gray-400 hover:bg-gray-100 hover:text-gray-600"
          }`}
        title={files.length >= maxFiles ? `Max ${maxFiles} files` : "Add photos & files"}
      >
        <Paperclip className="h-4 w-4" />
        <span className="text-xs">
          {files.length > 0 ? `${files.length} attached` : "Add photos & files"}
        </span>
      </button>

      {/* Drag overlay */}
      {isDragOver && (
        <div className="absolute inset-0 z-10 flex items-center justify-center rounded-lg border-2 border-dashed border-blue-400 bg-blue-50/80 pointer-events-none">
          <span className="text-xs font-medium text-blue-600">Drop files here</span>
        </div>
      )}
    </div>
  );
}

/** Render attached file chips – place this above or below the textarea */
export function AttachedFileList({
  files,
  onRemove,
}: {
  files: AttachedFile[];
  onRemove: (id: string) => void;
}) {
  if (files.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-2 px-1 pb-2">
      {files.map((f) => (
        <div
          key={f.id}
          className="group flex items-center gap-2 rounded-lg border border-gray-200 bg-gray-50 px-2.5 py-1.5 text-xs text-gray-700"
        >
          {f.preview ? (
            <img
              src={f.preview}
              alt={f.file.name}
              className="h-6 w-6 rounded object-cover"
            />
          ) : isImageFile(f.file) ? (
            <Image className="h-4 w-4 text-gray-400" />
          ) : (
            <FileText className="h-4 w-4 text-gray-400" />
          )}

          <span className="max-w-[120px] truncate">{f.file.name}</span>
          <span className="text-gray-400">{formatSize(f.file.size)}</span>

          <button
            type="button"
            onClick={() => onRemove(f.id)}
            className="ml-0.5 rounded p-0.5 text-gray-400 opacity-0 group-hover:opacity-100 hover:bg-gray-200 hover:text-gray-600 transition-all"
          >
            <X className="h-3 w-3" />
          </button>
        </div>
      ))}
    </div>
  );
}
