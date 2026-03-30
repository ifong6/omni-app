import { useEffect, useRef } from "react";
import type { CloudProvider } from "../../types";
import { useAuth } from "../../../../auth/AuthContext";
import { useCloudStorageStore } from "../../state/cloudStorageSlice";
import googleDriveLogo from "../../../../assets/google-drive.png";
import oneDriveLogo from "../../../../assets/onedrive.png";
import localDriveLogo from "../../../../assets/local-drive.png";
import { FLASK_API_BASE_URL as API_BASE } from "../../../../utils/flaskApiBase";

interface OnboardingProviderPickerProps {
  onProviderSelected: (provider: CloudProvider) => void;
  onLocalFilesSelected?: (files: File[]) => void;
}

/* ── Backend OAuth endpoints ── */
// Backend owns the OAuth client credentials (client_id, client_secret).
// Frontend just passes the Supabase user_id so the backend can map
// the provider identity to the correct app user record.
//
// Expected backend flow:
//   1. GET /api/auth/{provider}/authorize?user_id={supabase_uuid}
//   2. Backend builds the real OAuth URL (with its own client_id) and redirects
//   3. Provider redirects back to backend callback
//   4. Backend exchanges code for tokens, stores mapping: { user_id, provider, tokens }
//   5. Backend redirects user to /finance/oauth/callback?provider={provider}&status=success

const PROVIDER_AUTH_ENDPOINTS: Record<string, string> = {
  google_drive: `${API_BASE}/api/auth/google/authorize`,
  onedrive: `${API_BASE}/api/auth/microsoft/authorize`,
};

/* ── Provider choices ── */

const CHOICES: {
  provider: CloudProvider;
  label: string;
  description: string;
}[] = [
  {
    provider: "google_drive",
    label: "Google Drive",
    description: "Sign in with your Google account",
  },
  {
    provider: "onedrive",
    label: "OneDrive",
    description: "Sign in with your Microsoft account",
  },
  {
    provider: "local",
    label: "Local Drive",
    description: "Upload files from your computer",
  },
];

export function OnboardingProviderPicker({
  onProviderSelected: _onProviderSelected,
  onLocalFilesSelected,
}: OnboardingProviderPickerProps) {
  const { user } = useAuth();
  const { checkConnection, providers } = useCloudStorageStore();
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Check connection status for cloud providers on mount
  useEffect(() => {
    const userId = user?.id;
    if (!userId) return;
    for (const { provider } of CHOICES) {
      if (provider !== "local") {
        checkConnection(provider, userId);
      }
    }
  }, [user?.id, checkConnection]);

  const handleSelect = async (provider: CloudProvider) => {
    if (provider === "local") {
      fileInputRef.current?.click();
      return;
    }

    const userId = user?.id;
    if (!userId) return;

    // Ask backend if we already have a valid (or refreshable) token
    const connected = await checkConnection(provider, userId);
    if (connected) {
      _onProviderSelected(provider);
      return;
    }

    const endpoint = PROVIDER_AUTH_ENDPOINTS[provider];
    if (!endpoint) return;

    const params = new URLSearchParams({ user_id: userId });
    window.location.href = `${endpoint}?${params}`;
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    onLocalFilesSelected?.(Array.from(files));
    _onProviderSelected("local");
    e.target.value = "";
  };

  return (
    <div className="mx-auto max-w-sm rounded-xl border border-gray-200 bg-white p-5">
      <h3 className="text-center text-sm font-semibold text-gray-800">
        Connect your cloud storage
      </h3>
      <p className="mt-1 text-center text-xs text-gray-400">
        Sign in to access your finance files.
      </p>

      <div className="mt-4 flex flex-col gap-2">
        {CHOICES.map(({ provider, label, description }) => {
          const isConnected =
            provider !== "local" &&
            providers.some((p) => p.provider === provider && p.connected);

          return (
            <button
              key={provider}
              onClick={() => handleSelect(provider)}
              className="flex items-center gap-3 rounded-lg border border-gray-200 px-3 py-2.5 text-left transition-colors hover:border-blue-300 hover:bg-blue-50/50"
            >
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md">
                {provider === "google_drive" && (
                  <img src={googleDriveLogo} alt="Google Drive" className="h-5 w-5 object-contain" />
                )}
                {provider === "onedrive" && (
                  <img src={oneDriveLogo} alt="OneDrive" className="h-5 w-5 object-contain" />
                )}
                {provider === "local" && (
                  <img src={localDriveLogo} alt="Local Drive" className="h-5 w-5 object-contain" />
                )}
              </div>

              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-medium text-gray-800">{label}</p>
                  {isConnected && (
                    <span
                      role="link"
                      onClick={(e) => {
                        e.stopPropagation();
                        _onProviderSelected(provider);
                      }}
                      className="text-xs font-medium text-blue-600 hover:text-blue-700 hover:underline"
                    >
                      Go to My Files
                    </span>
                  )}
                </div>
                {isConnected ? (
                  <p className="flex items-center gap-1.5 text-xs text-emerald-600">
                    <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-500" />
                    Signed in
                  </p>
                ) : (
                  <p className="text-xs text-gray-400">{description}</p>
                )}
              </div>

            </button>
          );
        })}
      </div>

      <input
        ref={fileInputRef}
        type="file"
        multiple
        className="hidden"
        onChange={handleFileChange}
      />
    </div>
  );
}
