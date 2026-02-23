/** Accepted spreadsheet MIME types mapped to their extensions */
export const SPREADSHEET_ACCEPTED_MIMES: Record<string, string[]> = {
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx"],
  "application/vnd.ms-excel": [".xls"],
  "text/csv": [".csv"],
  "application/vnd.oasis.opendocument.spreadsheet": [".ods"],
};

/** Flat list of accepted file extensions (lowercase) */
export const SPREADSHEET_ACCEPTED_EXTENSIONS = Object.values(
  SPREADSHEET_ACCEPTED_MIMES
).flat();

/** Accept string for <input type="file"> */
export const SPREADSHEET_INPUT_ACCEPT = [
  ...Object.keys(SPREADSHEET_ACCEPTED_MIMES),
  ...SPREADSHEET_ACCEPTED_EXTENSIONS,
].join(",");

/** Maximum file size in bytes (50 MB) */
export const MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024;

export const RECONCILE_UPLOAD_LIMITS = {
  bankbook: { maxFiles: 1 },
  statement: { maxFiles: 3 },
} as const;

export type ReconcileSlotRole = keyof typeof RECONCILE_UPLOAD_LIMITS;

export interface ReconcileUploadedFile {
  id: string;
  file: File;
  role: ReconcileSlotRole;
  error?: string;
}
