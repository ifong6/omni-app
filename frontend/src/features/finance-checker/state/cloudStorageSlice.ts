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
  mockBrowseFolder,
} from "../mocks/cloud-storage";

const LS_KEY = "omni_default_cloud_provider";

function readDefaultProvider(): CloudProvider | null {
  const v = localStorage.getItem(LS_KEY);
  return v ? (v as CloudProvider) : null;
}

function readSavedToken(provider: CloudProvider): string | undefined {
  try {
    const raw = localStorage.getItem(`omni_oauth_${provider}`);
    if (!raw) return undefined;
    const { accessToken, expiresAt } = JSON.parse(raw);
    if (Date.now() >= expiresAt) {
      localStorage.removeItem(`omni_oauth_${provider}`);
      return undefined;
    }
    return accessToken;
  } catch {
    return undefined;
  }
}

function buildInitialProviders(): ProviderConnection[] {
  return MOCK_PROVIDERS.map((p) => {
    const savedToken = readSavedToken(p.provider);
    if (savedToken) {
      return { ...p, connected: true, accessToken: savedToken };
    }
    return p;
  });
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

  connectProvider: (provider: CloudProvider, token?: string) => void;
  disconnectProvider: (provider: CloudProvider) => void;
  searchFiles: (query: string, provider?: CloudProvider) => void;
  selectFile: (file: CloudStorageFile | null) => void;
  pinFolder: (folder: CloudStorageFolder) => void;
  unpinFolder: (folderId: string) => void;

  setDefaultProvider: (provider: CloudProvider) => void;
  clearDefaultProvider: () => void;
  browseTo: (provider: CloudProvider, path: string) => Promise<void>;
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

  connectProvider: (provider, token) =>
    set((s) => ({
      providers: s.providers.map((p) =>
        p.provider === provider
          ? { ...p, connected: true, accessToken: token }
          : p,
      ),
    })),

  disconnectProvider: (provider) => {
    localStorage.removeItem(`omni_oauth_${provider}`);
    set((s) => ({
      providers: s.providers.map((p) =>
        p.provider === provider
          ? { ...p, connected: false, userEmail: undefined, accessToken: undefined }
          : p,
      ),
    }));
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
    const current = get().defaultProvider;
    if (current) localStorage.removeItem(`omni_oauth_${current}`);
    localStorage.removeItem(LS_KEY);
    set((s) => ({
      defaultProvider: null,
      providers: s.providers.map((p) =>
        p.provider === current
          ? { ...p, connected: false, accessToken: undefined }
          : p,
      ),
    }));
  },

  browseTo: async (provider, path) => {
    if (provider === "onedrive") {
      const p = get().providers.find(x => x.provider === "onedrive");
      const token = p?.accessToken;
      if (token) {
        try {
          let url = "https://graph.microsoft.com/v1.0/me/drive/root/children";
          if (path !== "/" && path !== "") {
            const formattedPath = path.startsWith("/") ? path : `/${path}`;
            url = `https://graph.microsoft.com/v1.0/me/drive/root:${formattedPath}:/children`;
          }

          const response = await fetch(url, {
            headers: { Authorization: `Bearer ${token}` }
          });

          if (!response.ok) {
            console.error("OneDrive fetch failed:", await response.text());
            throw new Error("Failed to fetch from OneDrive");
          }

          const data = await response.json();

          const children: CloudStorageFolderNode[] = [];
          const files: CloudStorageFile[] = [];

          for (const item of data.value) {
            const itemPath = path === "/" ? `/${item.name}` : `${path}/${item.name}`;
            
            if (item.folder) {
              children.push({
                id: item.id,
                name: item.name,
                path: itemPath,
                provider: "onedrive",
                // @ts-ignore: dynamic metadata
                childCount: item.folder.childCount,
                modifiedAt: item.lastModifiedDateTime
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
                downloadUrl: item["@microsoft.graph.downloadUrl"]
              });
            }
          }

          const folderNode: CloudStorageFolderNode = {
            id: "od-dynamic",
            name: path === "/" ? "OneDrive" : path.split("/").pop() || "",
            path,
            provider: "onedrive",
            children,
            files
          };

          set({
            browsingProvider: provider,
            currentPath: path,
            currentFolder: folderNode,
          });
          return;
        } catch (e) {
          console.error("OneDrive fetch error:", e);
        }
      }
    }

    // No valid token — don't fall back to mock data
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
