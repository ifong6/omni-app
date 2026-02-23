import { useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import type { CloudProvider } from "../types";
import { useCloudStorageStore } from "../state/cloudStorageSlice";

/**
 * OAuth callback page.
 *
 * The backend handles the full OAuth exchange and then redirects the user to:
 *   /finance/oauth/callback?provider=google_drive&status=success
 *
 * This page reads the query params, updates the Zustand store,
 * and redirects to /finance.
 */
export default function OAuthCallbackPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { connectProvider, setDefaultProvider } = useCloudStorageStore();

  useEffect(() => {
    const provider = searchParams.get("provider") as CloudProvider | null;
    const status = searchParams.get("status");
    const accessToken = searchParams.get("access_token");
    const expiresIn = searchParams.get("expires_in");

    if (provider && status === "success") {
      connectProvider(provider, accessToken || undefined);
      setDefaultProvider(provider);

      if (accessToken) {
        const expiresAt = Date.now() + (Number(expiresIn) || 3600) * 1000;
        localStorage.setItem(`omni_oauth_${provider}`, JSON.stringify({
          accessToken,
          expiresAt,
        }));
      }
    }

    navigate("/finance", { replace: true });
  }, [searchParams, connectProvider, setDefaultProvider, navigate]);

  return (
    <div className="flex flex-1 items-center justify-center bg-[#F5F5F7]">
      <div className="flex flex-col items-center gap-3 text-gray-500">
        <Loader2 className="h-8 w-8 animate-spin" />
        <p className="text-sm">Connecting to cloud storage...</p>
      </div>
    </div>
  );
}
