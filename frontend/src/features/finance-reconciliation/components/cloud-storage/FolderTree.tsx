import { useEffect } from "react";
import { ChevronRight, Folder, FileSpreadsheet } from "lucide-react";
import type { CloudProvider, CloudStorageFile } from "../../types";
import { useCloudStorageStore } from "../../state/cloudStorageSlice";
import { useAuth } from "../../../../auth/AuthContext";

interface FolderTreeProps {
  provider: CloudProvider;
  onSelectFile: (file: CloudStorageFile) => void;
  selectedFileId?: string | null;
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function FolderTree({
  provider,
  onSelectFile,
  selectedFileId,
}: FolderTreeProps) {
  const { currentFolder, currentPath, browseTo, navigateUp } =
    useCloudStorageStore();
  const { user } = useAuth();
  const userId = user?.id;

  useEffect(() => {
    browseTo(provider, "/", userId);
  }, [provider, browseTo, userId]);

  // Breadcrumb segments
  const segments = currentPath === "/" ? [] : currentPath.split("/").filter(Boolean);

  return (
    <div className="flex flex-col">
      {/* Breadcrumb */}
      <div className="flex items-center gap-1 border-b border-gray-100 px-4 py-2 text-xs text-gray-500">
        <button
          onClick={() => browseTo(provider, "/", userId)}
          className="hover:text-blue-600"
        >
          {provider === "onedrive" ? "OneDrive" : provider === "google_drive" ? "Google Drive" : provider}
        </button>
        {segments.map((seg, i) => {
          const path = "/" + segments.slice(0, i + 1).join("/");
          return (
            <span key={path} className="flex items-center gap-1">
              <ChevronRight className="h-3 w-3" />
              <button
                onClick={() => browseTo(provider, path, userId)}
                className="hover:text-blue-600"
              >
                {seg}
              </button>
            </span>
          );
        })}
      </div>

      {/* Content */}
      <div className="max-h-80 overflow-auto">
        {/* Back row */}
        {currentPath !== "/" && (
          <button
            onClick={navigateUp}
            className="flex w-full items-center gap-2 px-4 py-2 text-sm text-gray-500 hover:bg-gray-50"
          >
            <ChevronRight className="h-4 w-4 rotate-180" />
            ..
          </button>
        )}

        {/* Sub-folders */}
        {currentFolder?.children?.map((child) => (
          <button
            key={child.id}
            onClick={() => browseTo(provider, child.path, userId)}
            className="flex w-full items-center gap-2 px-4 py-2 text-sm hover:bg-gray-50"
          >
            <Folder className="h-4 w-4 text-blue-400" />
            <span className="flex-1 text-left">{child.name}</span>
            <ChevronRight className="h-3.5 w-3.5 text-gray-300" />
          </button>
        ))}

        {/* Files */}
        {currentFolder?.files?.map((file) => (
          <button
            key={file.id}
            onClick={() => onSelectFile(file)}
            className={`flex w-full items-center gap-2 px-4 py-2 text-sm hover:bg-gray-50 ${
              file.id === selectedFileId ? "bg-blue-50" : ""
            }`}
          >
            <FileSpreadsheet className="h-4 w-4 text-green-500" />
            <span className="flex-1 truncate text-left">{file.name}</span>
            <span className="shrink-0 text-xs text-gray-400">
              {formatSize(file.size)}
            </span>
          </button>
        ))}

        {/* Empty state */}
        {!currentFolder?.children?.length && !currentFolder?.files?.length && currentPath !== "/" && (
          <p className="py-8 text-center text-sm text-gray-400">
            No files in this folder
          </p>
        )}
      </div>
    </div>
  );
}
