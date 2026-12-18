import { useCallback, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { ReconcileUploadedFile } from "../../types";
import { validateSpreadsheetFile } from "../../utils/spreadsheet-validation";
import { SpreadsheetFileChip } from "./SpreadsheetFileChip";

const XLSX_EXTENSIONS = [".xlsx", ".xls"];
const XLSX_INPUT_ACCEPT = [
  ".xlsx",
  ".xls",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/vnd.ms-excel",
].join(",");

function validateStatementFile(file: File): string | undefined {
  const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
  if (!XLSX_EXTENSIONS.includes(ext)) {
    return `Unsupported file type "${ext}". Only .xlsx / .xls statements are accepted.`;
  }
  const result = validateSpreadsheetFile(file);
  if (!result.valid) return result.error;
  return undefined;
}

interface StatementUploadHeroProps {
  onFileAccepted?: (file: File) => void;
  onFileCleared?: () => void;
}

export function StatementUploadHero({
  onFileAccepted,
  onFileCleared,
}: StatementUploadHeroProps = {}) {
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const acceptFile = useCallback(
    (candidate: File) => {
      const validationError = validateStatementFile(candidate);
      if (validationError) {
        setError(validationError);
        setFile(null);
        return;
      }
      setError(null);
      setFile(candidate);
      onFileAccepted?.(candidate);
    },
    [onFileAccepted]
  );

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
      const dropped = e.dataTransfer.files?.[0];
      if (dropped) acceptFile(dropped);
    },
    [acceptFile]
  );

  const handleInputChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const selected = e.target.files?.[0];
      if (selected) acceptFile(selected);
      e.target.value = "";
    },
    [acceptFile]
  );

  const handleRemove = useCallback(() => {
    setFile(null);
    setError(null);
    onFileCleared?.();
  }, [onFileCleared]);

  const chipFile: ReconcileUploadedFile | null = file
    ? { id: "local-statement", file, role: "statement" }
    : null;

  return (
    <div className="flex w-full flex-col items-center px-4 py-10 text-center">
      <h1 className="text-2xl font-bold tracking-tight text-gray-900">
        Reconcile a statement
      </h1>
      <p className="mt-3 max-w-md text-sm text-gray-500">
        Upload one monthly bank statement and it will be imported and matched
        against your documents automatically.
      </p>
      <p className="mt-1 text-sm text-gray-400">每次請上傳單一月份結單</p>

      <div className="mt-8 w-full max-w-xl">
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
          className={`flex min-h-[200px] cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 transition-colors ${
            dragOver
              ? "border-blue-400 bg-blue-50"
              : "border-gray-200 bg-[#F9F9FC] hover:border-gray-300"
          }`}
        >
          {!chipFile && (
            <div className="flex flex-col items-center gap-3">
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-green-800 text-xs font-bold text-white">
                XLS
              </div>
              <p className="text-base font-semibold text-gray-900">
                Drop statement here, or click to browse
              </p>
              <p className="text-xs text-gray-400">.xlsx / .xls</p>
            </div>
          )}

          {chipFile && (
            <div
              className="flex w-full max-w-sm flex-col gap-2"
              onClick={(e) => e.stopPropagation()}
            >
              <SpreadsheetFileChip file={chipFile} onRemove={handleRemove} />
            </div>
          )}
        </div>

        {error && <p className="mt-2 text-sm text-red-500">{error}</p>}

        <input
          ref={inputRef}
          type="file"
          accept={XLSX_INPUT_ACCEPT}
          className="hidden"
          onChange={handleInputChange}
        />

        <Link
          to="/"
          className="mt-4 block text-sm text-gray-400 no-underline hover:text-gray-600"
        >
          Back to home
        </Link>
      </div>
    </div>
  );
}
