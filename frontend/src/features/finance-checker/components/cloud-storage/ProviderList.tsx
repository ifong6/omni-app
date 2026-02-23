import { useCloudStorageStore } from "../../state/cloudStorageSlice";
import googleDriveLogo from "../../../../assets/google-drive.png";
import oneDriveLogo from "../../../../assets/onedrive.png";

const PROVIDER_LOGOS: Record<string, string> = {
  google_drive: googleDriveLogo,
  onedrive: oneDriveLogo,
};

export function ProviderList() {
  const { providers, connectProvider, disconnectProvider } =
    useCloudStorageStore();

  return (
    <div className="space-y-2">
      <h3 className="text-sm font-medium text-gray-500">Storage Providers</h3>
      {providers.map((p) => (
        <div
          key={p.provider}
          className="flex items-center justify-between rounded-lg border border-gray-200 bg-white px-4 py-3"
        >
          <div className="flex items-center gap-3">
            <span className="flex h-6 w-6 items-center justify-center">
              {PROVIDER_LOGOS[p.provider] ? (
                <img src={PROVIDER_LOGOS[p.provider]} alt={p.label} className="h-5 w-5 object-contain" />
              ) : (
                <span className="text-lg">{"\u2601"}</span>
              )}
            </span>
            <div>
              <p className="text-sm font-medium">{p.label}</p>
              {p.connected && p.userEmail && (
                <p className="text-xs text-gray-400">{p.userEmail}</p>
              )}
            </div>
          </div>
          <button
            onClick={() =>
              p.connected
                ? disconnectProvider(p.provider)
                : connectProvider(p.provider)
            }
            className={`rounded px-3 py-1 text-xs font-medium ${
              p.connected
                ? "border border-gray-300 text-gray-600 hover:bg-gray-50"
                : "bg-blue-600 text-white hover:bg-blue-700"
            }`}
          >
            {p.connected ? "Disconnect" : "Connect"}
          </button>
        </div>
      ))}
    </div>
  );
}
