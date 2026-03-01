import type { CloudStorageFile, SheetRole } from "../../types";

interface SmartFileSlotProps {
  role: SheetRole;
  label: string;
  file: CloudStorageFile | null;
  onReplace: () => void;
  onPinAsDefault?: () => void;
}

const PROVIDER_ICONS: Record<string, string> = {
  onedrive: "\uD83D\uDCE6",
  google_drive: "\uD83D\uDCBE",
  dropbox: "\uD83D\uDCE5",
  icloud: "\u2601\uFE0F",
  local: "\uD83D\uDCC1",
};

export function SmartFileSlot({
  role,
  label,
  file,
  onReplace,
  onPinAsDefault,
}: SmartFileSlotProps) {
  return (
    <div className="rounded-lg border border-gray-200 bg-white p-4">
      <div className="mb-2 flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wide text-gray-400">
          {label}
        </span>
        <span
          className={`rounded-full px-2 py-0.5 text-xs font-medium ${ROLE_COLORS[role]}`}
        >
          {role}
        </span>
      </div>

      {file ? (
        <div className="space-y-2">
          <div className="flex items-center gap-1.5">
            <span className="text-sm">{PROVIDER_ICONS[file.provider] ?? "\uD83D\uDCC4"}</span>
            <p className="truncate text-sm font-medium">{file.name}</p>
          </div>
          <p className="truncate text-xs text-gray-400">{file.path}</p>
          <div className="flex gap-2">
            <button
              onClick={onReplace}
              className="rounded border border-gray-300 px-2 py-1 text-xs text-gray-600 hover:bg-gray-50"
            >
              Replace
            </button>
            {onPinAsDefault && (
              <button
                onClick={onPinAsDefault}
                className="rounded border border-gray-300 px-2 py-1 text-xs text-gray-600 hover:bg-gray-50"
              >
                Pin as default
              </button>
            )}
            {file.webUrl && (
              <a
                href={file.webUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="rounded border border-gray-300 px-2 py-1 text-xs text-gray-600 hover:bg-gray-50"
              >
                Open
              </a>
            )}
          </div>
          <p className="text-xs text-gray-300">
            {(file.size / 1024).toFixed(0)} KB
            {" \u00B7 "}
            {new Date(file.modifiedAt).toLocaleDateString()}
            {" \u00B7 "}
            {file.provider}
          </p>
        </div>
      ) : (
        <button
          onClick={onReplace}
          className="w-full rounded-lg border-2 border-dashed border-gray-300 px-4 py-6 text-sm text-gray-400 hover:border-blue-400 hover:text-blue-500"
        >
          Select file...
        </button>
      )}
    </div>
  );
}

const ROLE_COLORS: Record<string, string> = {
  bankbook: "bg-green-100 text-green-700",
  statement: "bg-blue-100 text-blue-700",
  ledger: "bg-purple-100 text-purple-700",
  unknown: "bg-gray-100 text-gray-500",
};
