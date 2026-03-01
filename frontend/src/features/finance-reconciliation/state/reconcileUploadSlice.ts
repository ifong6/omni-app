import { create } from "zustand";
import type { ReconcileSlotRole, ReconcileUploadedFile } from "../types";
import { RECONCILE_UPLOAD_LIMITS } from "../types";
import { validateSpreadsheetFile } from "../utils/spreadsheet-validation";

interface ReconcileUploadState {
  bankbookFiles: ReconcileUploadedFile[];
  statementFiles: ReconcileUploadedFile[];

  addFiles: (role: ReconcileSlotRole, files: File[]) => string | null;
  removeFile: (role: ReconcileSlotRole, fileId: string) => void;
  clearSlot: (role: ReconcileSlotRole) => void;
  clearAll: () => void;
}

function slotKey(role: ReconcileSlotRole) {
  return role === "bankbook" ? "bankbookFiles" : "statementFiles";
}

let _fileCounter = 0;

export const useReconcileUploadStore = create<ReconcileUploadState>(
  (set, get) => ({
    bankbookFiles: [],
    statementFiles: [],

    addFiles: (role, files) => {
      const key = slotKey(role);
      const limit = RECONCILE_UPLOAD_LIMITS[role].maxFiles;
      const current = get()[key];

      // Validate each file
      const validated: ReconcileUploadedFile[] = [];
      for (const file of files) {
        const result = validateSpreadsheetFile(file);
        validated.push({
          id: `file-${++_fileCounter}`,
          file,
          role,
          error: result.valid ? undefined : result.error,
        });
      }

      // Check capacity
      const validCount =
        current.filter((f) => !f.error).length +
        validated.filter((f) => !f.error).length;

      if (validCount > limit) {
        return `Maximum ${limit} file${limit > 1 ? "s" : ""} allowed for ${role}`;
      }

      set({ [key]: [...current, ...validated] });
      return null;
    },

    removeFile: (role, fileId) => {
      const key = slotKey(role);
      set({ [key]: get()[key].filter((f) => f.id !== fileId) });
    },

    clearSlot: (role) => {
      set({ [slotKey(role)]: [] });
    },

    clearAll: () => set({ bankbookFiles: [], statementFiles: [] }),
  })
);
