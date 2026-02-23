import { useEffect, useRef, useState } from "react";
import { ChevronDown, Cloud, Settings } from "lucide-react";
import type { CloudProvider } from "../../types";
import { useCloudStorageStore } from "../../state/cloudStorageSlice";
import { useNavigate } from "react-router-dom";
import googleDriveLogo from "../../../../assets/google-drive.png";
import oneDriveLogo from "../../../../assets/onedrive.png";

const PROVIDER_LOGOS: Record<string, string> = {
  google_drive: googleDriveLogo,
  onedrive: oneDriveLogo,
};

interface ProviderSwitcherProps {
  currentProvider: CloudProvider;
  onSwitch: (provider: CloudProvider) => void;
}

const PROVIDER_LABELS: Record<string, string> = {
  onedrive: "OneDrive",
  google_drive: "Google Drive",
  dropbox: "Dropbox",
  icloud: "iCloud Drive",
  local: "Local Upload",
};

export function ProviderSwitcher({
  currentProvider,
  onSwitch,
}: ProviderSwitcherProps) {
  const { providers } = useCloudStorageStore();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  const otherConnected = providers.filter(
    (p) => p.connected && p.provider !== currentProvider && p.provider !== "local",
  );

  // Close on outside click
  useEffect(() => {
    if (!open) return;
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  return (
    <div ref={ref} className="relative flex items-center gap-2 px-4 py-2 border-b border-gray-100">
      {PROVIDER_LOGOS[currentProvider] ? (
        <img src={PROVIDER_LOGOS[currentProvider]} alt="" className="h-4 w-4 object-contain" />
      ) : (
        <Cloud className="h-4 w-4 text-gray-400" />
      )}
      <span className="text-sm font-medium text-gray-700">
        {PROVIDER_LABELS[currentProvider] ?? currentProvider}
      </span>

      {otherConnected.length > 0 && (
        <button
          onClick={() => setOpen(!open)}
          className="ml-auto flex items-center gap-1 text-xs text-gray-400 hover:text-gray-600"
        >
          Switch source
          <ChevronDown className={`h-3 w-3 transition-transform ${open ? "rotate-180" : ""}`} />
        </button>
      )}

      {open && (
        <div className="absolute right-4 top-full z-10 mt-1 min-w-[180px] rounded-lg border border-gray-200 bg-white py-1 shadow-lg">
          {otherConnected.map((p) => (
            <button
              key={p.provider}
              onClick={() => {
                onSwitch(p.provider);
                setOpen(false);
              }}
              className="flex w-full items-center gap-2 px-3 py-2 text-sm hover:bg-gray-50"
            >
              {PROVIDER_LOGOS[p.provider] ? (
                <img src={PROVIDER_LOGOS[p.provider]} alt="" className="h-3.5 w-3.5 object-contain" />
              ) : (
                <Cloud className="h-3.5 w-3.5 text-gray-400" />
              )}
              <div className="text-left">
                <p className="text-gray-700">{p.label}</p>
                {p.userEmail && (
                  <p className="text-xs text-gray-400">{p.userEmail}</p>
                )}
              </div>
            </button>
          ))}
          <div className="my-1 border-t border-gray-100" />
          <button
            onClick={() => {
              setOpen(false);
              navigate("/finance/storage");
            }}
            className="flex w-full items-center gap-2 px-3 py-2 text-sm text-gray-500 hover:bg-gray-50"
          >
            <Settings className="h-3.5 w-3.5" />
            Manage sources
          </button>
        </div>
      )}
    </div>
  );
}
