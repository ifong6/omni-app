/** Cloud storage provider identifiers. */
export type CloudProvider =
  | "onedrive"
  | "google_drive"
  | "dropbox"
  | "icloud"
  | "local";

export interface CloudStorageFile {
  id: string;
  name: string;
  path: string;
  provider: CloudProvider;
  mimeType: string;
  size: number;
  modifiedAt: string;
  webUrl?: string;
  downloadUrl?: string;
  /** Provider-specific metadata */
  meta?: Record<string, unknown>;
}

export interface CloudStorageFolder {
  id: string;
  name: string;
  path: string;
  provider: CloudProvider;
  childCount?: number;
}

/** Connection status for a single provider. */
export interface ProviderConnection {
  provider: CloudProvider;
  label: string;
  icon: string;
  connected: boolean;
  userEmail?: string;
  accessToken?: string;
}

/** Recursive folder node for tree browsing inside the file picker. */
export interface CloudStorageFolderNode {
  id: string;
  name: string;
  path: string;
  provider: CloudProvider;
  children?: CloudStorageFolderNode[];
  files?: CloudStorageFile[];
  loading?: boolean;
}
