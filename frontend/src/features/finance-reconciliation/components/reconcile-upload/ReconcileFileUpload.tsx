import { useEffect, useRef, useState } from "react";
import {
  ChevronRight,
  ChevronDown,
  MoreVertical,
  FileText,
  AlignLeft,
  List,
  Info,
  Plus,
  X
} from "lucide-react";
import { useCloudStorageStore } from "../../state/cloudStorageSlice";
import { useAuth } from "../../../../auth/AuthContext";
import { OnboardingProviderPicker } from "../cloud-storage/OnboardingProviderPicker";

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(isoString: string) {
  try {
    const date = new Date(isoString);
    return date.toLocaleDateString("en-US", { month: "long", day: "numeric" });
  } catch (e) {
    return isoString;
  }
}

// Custom solid folder icon matching the screenshot
function FlatFolderIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M10.1465 5.5H3.5C2.67157 5.5 2 6.17157 2 7V17.5C2 18.3284 2.67157 19 3.5 19H20.5C21.3284 19 22 18.3284 22 17.5V8.5C22 7.67157 21.3284 7 20.5 7H12.8535C12.3534 7 11.8845 6.74906 11.6041 6.32851L11.3959 5.92149C11.1155 5.50094 10.6466 5.25 10.1465 5.25H10.1465C10.1465 5.25 10.1465 5.5 10.1465 5.5Z" fill="#FBC02D"/>
    </svg>
  );
}

// Custom Excel icon matching the screenshot
function FlatExcelIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
      {/* Background document shadow */}
      <rect x="5" y="4" width="14" height="18" rx="1.5" fill="#E2E8F0"/>
      <rect x="4" y="3" width="14" height="18" rx="1.5" fill="#FFFFFF" stroke="#CBD5E1" strokeWidth="0.5"/>
      {/* Green square */}
      <rect x="3" y="8" width="10" height="10" rx="1" fill="#107C41"/>
      {/* X letter */}
      <path d="M5.5 10.5L7.5 15.5M10.5 10.5L8.5 15.5M7.5 12.5L5.5 15.5M7.5 12.5L10.5 15.5M7.5 12.5L5.5 10.5M7.5 12.5L10.5 10.5" stroke="white" strokeWidth="1.2" strokeLinecap="round"/>
    </svg>
  );
}

// Custom Word icon matching the screenshot (for variety if needed)
function FlatWordIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
      <rect x="5" y="4" width="14" height="18" rx="1.5" fill="#E2E8F0"/>
      <rect x="4" y="3" width="14" height="18" rx="1.5" fill="#FFFFFF" stroke="#CBD5E1" strokeWidth="0.5"/>
      <rect x="3" y="8" width="10" height="10" rx="1" fill="#185ABD"/>
      <path d="M5.5 10.5L6.5 15.5L8 13L9.5 15.5L10.5 10.5" stroke="white" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  );
}

export function ReconcileFileUpload() {
  const { defaultProvider, setDefaultProvider, providers, currentFolder, currentPath, browseTo, navigateUp } = useCloudStorageStore();
  const { user } = useAuth();
  const userId = user?.id;

  const [isChangingProvider, setIsChangingProvider] = useState(false);
  const [localFiles, setLocalFiles] = useState<File[]>([]);
  const addFilesRef = useRef<HTMLInputElement>(null);

  const isLocal = defaultProvider === "local";
  const providerConnected = defaultProvider
    ? isLocal || providers.some((p) => p.provider === defaultProvider && p.connected)
    : false;

  useEffect(() => {
    if (defaultProvider && providerConnected) {
      browseTo(defaultProvider, "/", userId);
    }
  }, [defaultProvider, providerConnected, browseTo, userId]);

  const showOnboarding = !defaultProvider || !providerConnected;

  if (showOnboarding || isChangingProvider) {
    return (
      <div className="w-full h-full flex flex-col items-center pt-20">
        <h2 className="text-2xl font-semibold text-gray-800 mb-6">
          {isChangingProvider ? "Switch cloud storage" : "Connect your cloud storage"}
        </h2>
        <OnboardingProviderPicker
          onProviderSelected={(provider) => {
            setIsChangingProvider(false);
            if (provider !== defaultProvider) {
              useCloudStorageStore.getState().clearDefaultProvider();
              setDefaultProvider(provider);
            }
          }}
          onLocalFilesSelected={(files) => {
            setLocalFiles((prev) => [...prev, ...files]);
          }}
        />
        {isChangingProvider && (
          <button
            onClick={() => setIsChangingProvider(false)}
            className="mt-4 text-sm text-gray-500 hover:text-gray-700 transition-colors"
          >
            Cancel
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col w-full h-full text-[#333333]">
      {/* Top Header Row */}
      <div className="flex items-center justify-between mb-8">
        <div className="flex items-center gap-4">
          <h1 className="text-2xl font-semibold tracking-tight text-gray-900">
            My files
          </h1>
          {defaultProvider && (
            <button
              onClick={() => setIsChangingProvider(true)}
              className="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-600 shadow-sm hover:bg-gray-50 transition-colors mt-0.5"
            >
              Change provider
            </button>
          )}
          {isLocal && (
            <>
              <button
                onClick={() => addFilesRef.current?.click()}
                className="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-xs font-medium text-gray-600 shadow-sm hover:bg-gray-50 transition-colors mt-0.5"
              >
                <Plus className="h-3.5 w-3.5" />
                Add files
              </button>
              <input
                ref={addFilesRef}
                type="file"
                multiple
                className="hidden"
                onChange={(e) => {
                  if (e.target.files) {
                    setLocalFiles((prev) => [...prev, ...Array.from(e.target.files!)]);
                  }
                  e.target.value = "";
                }}
              />
            </>
          )}
        </div>
      </div>

      <div className="w-full border border-gray-100 rounded-lg shadow-sm bg-white overflow-hidden">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-gray-200 bg-white">
              <th className="py-3 px-5 font-normal text-[13px] text-gray-500 w-[50%]">
                <div className="flex items-center gap-2 group cursor-pointer hover:text-gray-800 transition-colors">
                  <FileText className="h-[14px] w-[14px] text-gray-400" />
                  Name
                  <ChevronDown className="h-3 w-3 opacity-0 group-hover:opacity-100 transition-opacity" />
                </div>
              </th>
              <th className="py-3 px-4 font-normal text-[13px] text-gray-500 w-[20%]">
                <div className="flex items-center gap-1 group cursor-pointer hover:text-gray-800 transition-colors">
                  Modified
                  <ChevronDown className="h-3 w-3 opacity-0 group-hover:opacity-100 transition-opacity" />
                </div>
              </th>
              <th className="py-3 px-4 font-normal text-[13px] text-gray-500 w-[15%]">
                <div className="flex items-center gap-1 group cursor-pointer hover:text-gray-800 transition-colors">
                  File size
                  <ChevronDown className="h-3 w-3 opacity-0 group-hover:opacity-100 transition-opacity" />
                </div>
              </th>
              <th className="py-3 px-4 font-normal text-[13px] text-gray-500 w-[15%]">
                {isLocal ? "" : (
                  <div className="flex items-center gap-1 group cursor-pointer hover:text-gray-800 transition-colors">
                    Sharing
                    <ChevronDown className="h-3 w-3 opacity-0 group-hover:opacity-100 transition-opacity" />
                  </div>
                )}
              </th>
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-100">
            {isLocal ? (
              <>
                {localFiles.map((file, idx) => {
                  const isWord = file.name.endsWith('.doc') || file.name.endsWith('.docx');
                  return (
                    <tr key={`${file.name}-${idx}`} className="hover:bg-[#F3F4F6] transition-colors group">
                      <td className="py-3 px-5 flex items-center gap-4">
                        {isWord ? <FlatWordIcon /> : <FlatExcelIcon />}
                        <span className="text-[13px] text-[#242424] truncate max-w-[400px]">
                          {file.name}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-[13px] text-[#616161]">
                        {formatDate(new Date(file.lastModified).toISOString())}
                      </td>
                      <td className="py-3 px-4 text-[13px] text-[#616161]">{formatSize(file.size)}</td>
                      <td className="py-3 px-4">
                        <button
                          onClick={() => setLocalFiles((prev) => prev.filter((_, i) => i !== idx))}
                          className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-gray-200 transition-all"
                          title="Remove file"
                        >
                          <X className="h-3.5 w-3.5 text-gray-400" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
                {localFiles.length === 0 && (
                  <tr>
                    <td colSpan={4} className="py-12 text-center text-sm text-gray-400">
                      No files added yet. Click "Add files" to upload from your computer.
                    </td>
                  </tr>
                )}
              </>
            ) : (
              <>
                {/* Back Row */}
                {currentPath !== "/" && (
                  <tr
                    onClick={navigateUp}
                    className="cursor-pointer hover:bg-[#F3F4F6] transition-colors group"
                  >
                    <td className="py-3 px-5 flex items-center gap-4">
                      <div className="w-[24px] h-[24px] flex items-center justify-center">
                        <ChevronRight className="h-5 w-5 text-gray-400 rotate-180" />
                      </div>
                      <span className="text-[14px] text-gray-800">..</span>
                    </td>
                    <td className="py-3 px-4"></td>
                    <td className="py-3 px-4"></td>
                    <td className="py-3 px-4"></td>
                  </tr>
                )}

                {/* Folders */}
                {currentFolder?.children?.map((child) => {
                  // @ts-ignore
                  const childCount = child.childCount;
                  // @ts-ignore
                  const modifiedAt = child.modifiedAt;
                  return (
                    <tr
                      key={child.id}
                      onClick={() => browseTo(defaultProvider, child.path, userId)}
                      className="cursor-pointer hover:bg-[#F3F4F6] transition-colors group"
                    >
                      <td className="py-3 px-5 flex items-center gap-4">
                        <FlatFolderIcon />
                        <span className="text-[13px] text-[#242424] hover:underline">{child.name}</span>
                      </td>
                      <td className="py-3 px-4 text-[13px] text-[#616161]">
                        {modifiedAt ? formatDate(modifiedAt) : "February 12"}
                      </td>
                      <td className="py-3 px-4 text-[13px] text-[#616161]">
                        {childCount !== undefined ? `${childCount} items` : '0 items'}
                      </td>
                      <td className="py-3 px-4 text-[13px] text-[#616161]">Private</td>
                    </tr>
                  );
                })}

                {/* Files */}
                {currentFolder?.files?.map((file) => {
                  const isWord = file.name.endsWith('.doc') || file.name.endsWith('.docx');
                  return (
                    <tr
                      key={file.id}
                      onClick={() => {
                        if (file.webUrl) {
                          window.open(file.webUrl, "_blank", "noopener,noreferrer");
                        }
                      }}
                      className="hover:bg-[#F3F4F6] transition-colors cursor-pointer group"
                    >
                      <td className="py-3 px-5 flex items-center gap-4">
                        {isWord ? <FlatWordIcon /> : <FlatExcelIcon />}
                        <span className="text-[13px] text-[#242424] hover:underline truncate max-w-[400px]">
                          {file.name}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-[13px] text-[#616161]">{formatDate(file.modifiedAt)}</td>
                      <td className="py-3 px-4 text-[13px] text-[#616161]">{formatSize(file.size)}</td>
                      <td className="py-3 px-4 text-[13px] text-[#616161]">Private</td>
                    </tr>
                  );
                })}

                {/* Empty State */}
                {(!currentFolder?.children?.length && !currentFolder?.files?.length && currentPath !== "/") && (
                  <tr>
                    <td colSpan={4} className="py-12 text-center text-sm text-gray-400">
                      This folder is empty.
                    </td>
                  </tr>
                )}
              </>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}