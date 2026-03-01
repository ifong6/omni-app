import { useEffect, useState } from "react";
import { ArrowLeft, X } from "lucide-react";
import type { CloudProvider, CloudStorageFile } from "../../types";
import { SPREADSHEET_INPUT_ACCEPT } from "../../types";
import { useCloudStorageStore } from "../../state/cloudStorageSlice";
import { FolderTree } from "./FolderTree";
import { ProviderSwitcher } from "./ProviderSwitcher";
import { LocalDropZone } from "./LocalDropZone";
import { OnboardingProviderPicker } from "./OnboardingProviderPicker";

interface FilePickerDialogProps {
  open: boolean;
  onClose: () => void;
  onSelect: (file: CloudStorageFile) => void;
  onLocalFiles?: (files: File[]) => void;
  title?: string;
  multiple?: boolean;
}

export function FilePickerDialog({
  open,
  onClose,
  onSelect,
  onLocalFiles,
  title = "Select File",
  multiple,
}: FilePickerDialogProps) {
  const { defaultProvider, setDefaultProvider } = useCloudStorageStore();
  const [selectedFile, setSelectedFile] = useState<CloudStorageFile | null>(null);
  const [activeProvider, setActiveProvider] = useState<CloudProvider | null>(null);
  const [showOnboarding, setShowOnboarding] = useState(false);

  // Reset state when dialog opens
  useEffect(() => {
    if (open) {
      setSelectedFile(null);
      setActiveProvider(defaultProvider);
      setShowOnboarding(false);
    }
  }, [open, defaultProvider]);

  if (!open) return null;

  const handleConfirm = () => {
    if (selectedFile) {
      onSelect(selectedFile);
      onClose();
    }
  };

  const handleLocalFiles = (files: File[]) => {
    onLocalFiles?.(files);
    onClose();
  };

  const handleOnboardingSelect = (provider: CloudProvider) => {
    if (provider === "local") {
      setShowOnboarding(false);
    } else {
      setDefaultProvider(provider);
      setActiveProvider(provider);
      setShowOnboarding(false);
    }
  };

  const handleBackToProviders = () => {
    setActiveProvider(null);
    setSelectedFile(null);
    setShowOnboarding(true);
  };

  // Tier 1: No cloud provider connected and not showing onboarding
  const isLocalOnly = !defaultProvider && !activeProvider && !showOnboarding;
  // Tier 2/3: browsing a cloud provider
  const isBrowsing = !!activeProvider && !showOnboarding;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div className="flex w-full max-w-xl flex-col rounded-xl bg-white shadow-xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-gray-200 px-5 py-4">
          <div className="flex items-center gap-2">
            {/* Back to providers button when browsing */}
            {isBrowsing && (
              <button
                onClick={handleBackToProviders}
                className="rounded p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
                aria-label="Back to provider selection"
              >
                <ArrowLeft className="h-4 w-4" />
              </button>
            )}
            <h2 className="text-base font-semibold">{title}</h2>
          </div>
          <button
            onClick={onClose}
            className="rounded p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        {showOnboarding ? (
          <div className="p-5">
            <OnboardingProviderPicker onProviderSelected={handleOnboardingSelect} />
          </div>
        ) : isLocalOnly ? (
          /* Tier 1 — local only */
          <div className="space-y-4 p-5">
            <LocalDropZone
              accept={SPREADSHEET_INPUT_ACCEPT}
              multiple={multiple}
              onFiles={handleLocalFiles}
            />
            <button
              onClick={() => setShowOnboarding(true)}
              className="w-full text-center text-sm text-blue-600 hover:underline"
            >
              Connect cloud storage for faster access &rarr;
            </button>
          </div>
        ) : (
          /* Tier 2/3 — cloud provider browsing */
          <>
            <ProviderSwitcher
              currentProvider={activeProvider!}
              onSwitch={setActiveProvider}
            />
            <FolderTree
              provider={activeProvider!}
              onSelectFile={setSelectedFile}
              selectedFileId={selectedFile?.id}
            />
            <div className="border-t border-gray-100 px-5 py-3">
              <LocalDropZone
                accept={SPREADSHEET_INPUT_ACCEPT}
                multiple={multiple}
                onFiles={handleLocalFiles}
                compact
              />
            </div>
          </>
        )}

        {/* Footer */}
        {isBrowsing ? (
          <div className="flex justify-end gap-2 border-t border-gray-200 px-5 py-3">
            <button
              onClick={onClose}
              className="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50"
            >
              Cancel
            </button>
            <button
              onClick={handleConfirm}
              disabled={!selectedFile}
              className="rounded-lg bg-blue-600 px-4 py-2 text-sm text-white hover:bg-blue-700 disabled:bg-gray-200 disabled:text-gray-400"
            >
              OK
            </button>
          </div>
        ) : (
          <div className="flex justify-end border-t border-gray-200 px-5 py-3">
            <button
              onClick={onClose}
              className="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-600 hover:bg-gray-50"
            >
              Cancel
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
