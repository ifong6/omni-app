import type {
  CloudProvider,
  CloudStorageFile,
  CloudStorageFolder,
  CloudStorageFolderNode,
  ProviderConnection,
} from "../types";

/** Mock provider connections — all 5 choices. */
export const MOCK_PROVIDERS: ProviderConnection[] = [
  {
    provider: "onedrive",
    label: "OneDrive",
    icon: "cloud",
    connected: false,
  },
  {
    provider: "google_drive",
    label: "Google Drive",
    icon: "cloud",
    connected: false,
  },
  {
    provider: "dropbox",
    label: "Dropbox",
    icon: "cloud",
    connected: false,
  },
  {
    provider: "icloud",
    label: "iCloud Drive",
    icon: "cloud",
    connected: false,
  },
  {
    provider: "local",
    label: "Local Upload",
    icon: "upload",
    connected: true,
  },
];

/** Mock files that would come from connected providers. */
export const MOCK_FILES: CloudStorageFile[] = [
  {
    id: "od-bankbook-2026",
    name: "Bankbook_2026.xlsx",
    path: "/Finance/Bankbook_2026.xlsx",
    provider: "onedrive",
    mimeType:
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    size: 245_000,
    modifiedAt: "2026-02-15T09:30:00Z",
    webUrl: "https://onedrive.live.com/view/bankbook_2026",
  },
  {
    id: "od-statement-jan",
    name: "Statement_Jan_2026.xlsx",
    path: "/Finance/Statements/Statement_Jan_2026.xlsx",
    provider: "onedrive",
    mimeType:
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    size: 128_000,
    modifiedAt: "2026-02-01T14:00:00Z",
    webUrl: "https://onedrive.live.com/view/statement_jan_2026",
  },
  {
    id: "od-statement-feb",
    name: "Statement_Feb_2026.xlsx",
    path: "/Finance/Statements/Statement_Feb_2026.xlsx",
    provider: "onedrive",
    mimeType:
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    size: 134_000,
    modifiedAt: "2026-02-15T14:00:00Z",
    webUrl: "https://onedrive.live.com/view/statement_feb_2026",
  },
  {
    id: "gd-ledger-q1",
    name: "Ledger_Q1_2026.xlsx",
    path: "/Accounting/Ledger_Q1_2026.xlsx",
    provider: "google_drive",
    mimeType:
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    size: 310_000,
    modifiedAt: "2026-01-31T10:00:00Z",
    webUrl: "https://drive.google.com/file/d/ledger_q1",
  },
  {
    id: "db-invoices",
    name: "Invoices_Feb_2026.xlsx",
    path: "/Shared/Invoices_Feb_2026.xlsx",
    provider: "dropbox",
    mimeType:
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    size: 89_000,
    modifiedAt: "2026-02-10T11:00:00Z",
  },
];

export const MOCK_FOLDERS: CloudStorageFolder[] = [
  {
    id: "od-finance",
    name: "Finance",
    path: "/Finance",
    provider: "onedrive",
    childCount: 12,
  },
  {
    id: "od-statements",
    name: "Statements",
    path: "/Finance/Statements",
    provider: "onedrive",
    childCount: 6,
  },
  {
    id: "gd-accounting",
    name: "Accounting",
    path: "/Accounting",
    provider: "google_drive",
    childCount: 8,
  },
];

export const MOCK_FOLDER_TREES: Partial<
  Record<CloudProvider, CloudStorageFolderNode>
> = {
  onedrive: {
    id: "od-root",
    name: "OneDrive",
    path: "/",
    provider: "onedrive",
    children: [
      {
        id: "od-finance",
        name: "Finance",
        path: "/Finance",
        provider: "onedrive",
        children: [
          {
            id: "od-fin-2026",
            name: "2026",
            path: "/Finance/2026",
            provider: "onedrive",
            children: [
              {
                id: "od-fin-2026-jan",
                name: "January",
                path: "/Finance/2026/January",
                provider: "onedrive",
                children: [],
                files: [MOCK_FILES[0], MOCK_FILES[1]],
              },
              {
                id: "od-fin-2026-feb",
                name: "February",
                path: "/Finance/2026/February",
                provider: "onedrive",
                children: [],
                files: [MOCK_FILES[2]],
              },
            ],
          },
        ],
      },
    ],
  },
  google_drive: {
    id: "gd-root",
    name: "Google Drive",
    path: "/",
    provider: "google_drive",
    children: [
      {
        id: "gd-accounting",
        name: "Accounting",
        path: "/Accounting",
        provider: "google_drive",
        children: [],
        files: [MOCK_FILES[3]],
      },
    ],
  },
};

/**
 * Simulate browsing to a folder path within a provider's tree.
 * Returns the matching node, or null if not found.
 */
export function mockBrowseFolder(
  provider: CloudProvider,
  path: string,
): CloudStorageFolderNode | null {
  const root = MOCK_FOLDER_TREES[provider];
  if (!root) return null;
  if (path === "/") return root;

  const segments = path.split("/").filter(Boolean);
  let current: CloudStorageFolderNode | undefined = root;

  for (const seg of segments) {
    current = current?.children?.find(
      (c) => c.name.toLowerCase() === seg.toLowerCase(),
    );
    if (!current) return null;
  }

  return current ?? null;
}

/** Simulate a search across all connected providers. */
export function mockSearchFiles(
  query: string,
  provider?: CloudProvider,
): CloudStorageFile[] {
  const q = query.toLowerCase();
  return MOCK_FILES.filter((f) => {
    if (provider && f.provider !== provider) return false;
    return f.name.toLowerCase().includes(q) || f.path.toLowerCase().includes(q);
  });
}
