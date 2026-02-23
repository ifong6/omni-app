import {
  SPREADSHEET_ACCEPTED_EXTENSIONS,
  SPREADSHEET_ACCEPTED_MIMES,
  MAX_FILE_SIZE_BYTES,
} from "../types";

export interface ValidationResult {
  valid: boolean;
  error?: string;
}

export function validateSpreadsheetFile(file: File): ValidationResult {
  // Extension check
  const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
  const extValid = SPREADSHEET_ACCEPTED_EXTENSIONS.includes(ext);

  // MIME check – browsers may report an empty MIME for some spreadsheet types,
  // so we only reject when the MIME is present AND unrecognised.
  const mimeValid =
    !file.type || Object.keys(SPREADSHEET_ACCEPTED_MIMES).includes(file.type);

  if (!extValid && !mimeValid) {
    return {
      valid: false,
      error: `Unsupported file type "${ext}". Accepted: ${SPREADSHEET_ACCEPTED_EXTENSIONS.join(", ")}`,
    };
  }

  if (!extValid) {
    return {
      valid: false,
      error: `Unsupported extension "${ext}". Accepted: ${SPREADSHEET_ACCEPTED_EXTENSIONS.join(", ")}`,
    };
  }

  // Size check
  if (file.size > MAX_FILE_SIZE_BYTES) {
    const sizeMB = (file.size / (1024 * 1024)).toFixed(1);
    return {
      valid: false,
      error: `File too large (${sizeMB} MB). Maximum allowed: 50 MB`,
    };
  }

  return { valid: true };
}
