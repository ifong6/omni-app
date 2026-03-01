import { ProviderList } from "../components/cloud-storage/ProviderList";
import { useCloudStorageStore } from "../state/cloudStorageSlice";

export default function CloudStoragePage() {
  const { recentFiles } = useCloudStorageStore();

  return (
    <div className="flex flex-1 flex-col items-center bg-[#F5F5F7] p-6 text-gray-900">
      <div className="w-full max-w-4xl space-y-6">
        <h2 className="text-lg font-semibold">Cloud Storage</h2>
        <ProviderList />

        <div>
          <h3 className="mb-2 text-sm font-medium text-gray-500">
            Recent Files
          </h3>
          <div className="space-y-1">
            {recentFiles.map((f) => (
              <div
                key={f.id}
                className="flex items-center gap-3 rounded-lg border border-gray-200 bg-white px-4 py-3"
              >
                <span className="text-lg">{"\uD83D\uDCCA"}</span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{f.name}</p>
                  <p className="truncate text-xs text-gray-400">
                    {f.path} &middot; {f.provider} &middot;{" "}
                    {new Date(f.modifiedAt).toLocaleDateString()}
                  </p>
                </div>
                {f.webUrl && (
                  <a
                    href={f.webUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="rounded border border-gray-300 px-2 py-1 text-xs text-gray-500 hover:bg-gray-50"
                  >
                    Open
                  </a>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
