import { create } from "zustand";
import type {
  CloudProvider,
  CloudStorageFile,
  CloudStorageFolder,
  CloudStorageFolderNode,
  ProviderConnection,
} from "../types";
import {
  MOCK_PROVIDERS,
  MOCK_FILES,
  MOCK_FOLDERS,
  mockSearchFiles,
} from "../mocks/cloud-storage";
import { FLASK_API_BASE_URL as API_BASE } from "../../../utils/flaskApiBase";

const LS_KEY = "omni_default_cloud_provider";

function readDefaultProvider(): CloudProvider | null {
  const v = localStorage.getItem(LS_KEY);
  return v ? (v as CloudProvider) : null;
}

function buildInitialProviders(): ProviderConnection[] {
  return MOCK_PROVIDERS.map((p) => ({ ...p, connected: false }));
}

interface CloudStorageState {
  providers: ProviderConnection[];
  recentFiles: CloudStorageFile[];
  pinnedFolders: CloudStorageFolder[];
  searchResults: CloudStorageFile[];
  selectedFile: CloudStorageFile | null;

  // Folder browsing
  defaultProvider: CloudProvider | null;
  browsingProvider: CloudProvider | null;
  currentPath: string;
  currentFolder: CloudStorageFolderNode | null;
  _browsingUserId: string | undefined;

  connectProvider: (provider: CloudProvider) => void;
  disconnectProvider: (provider: CloudProvider) => void;
  checkConnection: (provider: CloudProvider, userId: string) => Promise<boolean>;
  searchFiles: (query: string, provider?: CloudProvider) => void;
  selectFile: (file: CloudStorageFile | null) => void;
  pinFolder: (folder: CloudStorageFolder) => void;
  unpinFolder: (folderId: string) => void;

  setDefaultProvider: (provider: CloudProvider) => void;
  clearDefaultProvider: () => void;
  browseTo: (provider: CloudProvider, path: string, userId?: string) => Promise<void>;
  navigateUp: () => void;
}

export const useCloudStorageStore = create<CloudStorageState>((set, get) => ({
  providers: buildInitialProviders(),
  recentFiles: MOCK_FILES,
  pinnedFolders: MOCK_FOLDERS,
  searchResults: [],
  selectedFile: null,

  defaultProvider: readDefaultProvider(),
  browsingProvider: null,
  currentPath: "/",
  currentFolder: null,
  _browsingUserId: undefined,

  connectProvider: (provider) =>
    set((s) => ({
      providers: s.providers.map((p) =>
        p.provider === provider ? { ...p, connected: true } : p,
      ),
    })),

  disconnectProvider: (provider) => {
    set((s) => ({
      providers: s.providers.map((p) =>
        p.provider === provider
          ? { ...p, connected: false, userEmail: undefined }
          : p,
      ),
    }));
  },

  checkConnection: async (provider, userId) => {
    // Only OneDrive has a backend status endpoint for now
    if (provider !== "onedrive") return false;

    try {
      const resp = await fetch(
        `${API_BASE}/api/onedrive/status?user_id=${encodeURIComponent(userId)}`,
      );
      if (!resp.ok) return false;
      const data = await resp.json();
      const connected = !!data.connected;
      set((s) => ({
        providers: s.providers.map((p) =>
          p.provider === provider ? { ...p, connected } : p,
        ),
      }));
      return connected;
    } catch {
      return false;
    }
  },

  searchFiles: (query, provider) =>
    set({ searchResults: mockSearchFiles(query, provider) }),

  selectFile: (file) => set({ selectedFile: file }),

  pinFolder: (folder) =>
    set((s) => ({
      pinnedFolders: s.pinnedFolders.some((f) => f.id === folder.id)
        ? s.pinnedFolders
        : [...s.pinnedFolders, folder],
    })),

  unpinFolder: (folderId) =>
    set((s) => ({
      pinnedFolders: s.pinnedFolders.filter((f) => f.id !== folderId),
    })),

  setDefaultProvider: (provider) => {
    localStorage.setItem(LS_KEY, provider);
    set({ defaultProvider: provider });
  },

  clearDefaultProvider: () => {
    localStorage.removeItem(LS_KEY);
    set((s) => ({
      defaultProvider: null,
      providers: s.providers.map((p) =>
        p.provider === s.defaultProvider
          ? { ...p, connected: false }
          : p,
      ),
    }));
  },

  browseTo: async (provider, path, userId) => {
    if (userId) set({ _browsingUserId: userId });
    const effectiveUserId = userId || get()._browsingUserId;

    if (provider === "onedrive" && effectiveUserId) {
      try {
        const params = new URLSearchParams({
          user_id: effectiveUserId,
          path,
        });
        const response = await fetch(
          `${API_BASE}/api/onedrive/browse?${params}`,
        );

        if (response.status === 401) {
          // Token gone — mark disconnected
          set((s) => ({
            browsingProvider: provider,
            currentPath: path,
            currentFolder: null,
            providers: s.providers.map((p) =>
              p.provider === "onedrive" ? { ...p, connected: false } : p,
            ),
          }));
          return;
        }

        if (!response.ok) {
          console.error("OneDrive browse failed:", await response.text());
          throw new Error("Failed to fetch from OneDrive");
        }

        const items = await response.json();

        const children: CloudStorageFolderNode[] = [];
        const files: CloudStorageFile[] = [];

        for (const item of items) {
          const itemPath =
            path === "/" ? `/${item.name}` : `${path}/${item.name}`;

          if (item.folder) {
            children.push({
              id: item.id,
              name: item.name,
              path: itemPath,
              provider: "onedrive",
            });
          } else {
            files.push({
              id: item.id,
              name: item.name,
              path: itemPath,
              provider: "onedrive",
              mimeType: item.file?.mimeType || "application/octet-stream",
              size: item.size,
              modifiedAt: item.lastModifiedDateTime,
              webUrl: item.webUrl,
              downloadUrl: item["@microsoft.graph.downloadUrl"],
            });
          }
        }

        const folderNode: CloudStorageFolderNode = {
          id: "od-dynamic",
          name: path === "/" ? "OneDrive" : path.split("/").pop() || "",
          path,
          provider: "onedrive",
          children,
          files,
        };

        set({
          browsingProvider: provider,
          currentPath: path,
          currentFolder: folderNode,
        });
        return;
      } catch (e) {
        console.error("OneDrive browse error:", e);
      }
    }

    // Fallback — no userId or non-onedrive provider
    set({
      browsingProvider: provider,
      currentPath: path,
      currentFolder: null,
    });
  },

  navigateUp: () => {
    const { currentPath, browsingProvider } = get();
    if (!browsingProvider || currentPath === "/") return;
    const segments = currentPath.split("/").filter(Boolean);
    segments.pop();
    const parentPath = segments.length ? "/" + segments.join("/") : "/";
    get().browseTo(browsingProvider, parentPath);
  },
}));
