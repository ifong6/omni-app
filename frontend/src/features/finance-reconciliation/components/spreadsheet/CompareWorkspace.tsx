import { useState } from "react";
import type { CloudStorageFile } from "../../types";
import { SmartFileSlot } from "../cloud-storage/SmartFileSlot";
import { FilePickerDialog } from "../cloud-storage/FilePickerDialog";
import { MOCK_FILES } from "../../mocks/cloud-storage";

export function CompareWorkspace() {
  const [leftFile, setLeftFile] = useState<CloudStorageFile | null>(
    MOCK_FILES[0] ?? null,
  );
  const [rightFile, setRightFile] = useState<CloudStorageFile | null>(
    MOCK_FILES[1] ?? null,
  );
  const [pickerTarget, setPickerTarget] = useState<"left" | "right" | null>(
    null,
  );

  return (
    <div className="space-y-4">
      <h2 className="text-lg font-semibold">Compare Workspace</h2>

      <div className="grid grid-cols-2 gap-4">
        <SmartFileSlot
          role="bankbook"
          label="Left — Bankbook"
          file={leftFile}
          onReplace={() => setPickerTarget("left")}
        />
        <SmartFileSlot
          role="statement"
          label="Right — Statement"
          file={rightFile}
          onReplace={() => setPickerTarget("right")}
        />
      </div>

      {/* Preview area */}
      <div className="grid grid-cols-2 gap-4">
        <PreviewPane file={leftFile} />
        <PreviewPane file={rightFile} />
      </div>

      <FilePickerDialog
        open={pickerTarget !== null}
        onClose={() => setPickerTarget(null)}
        onSelect={(f) => {
          if (pickerTarget === "left") setLeftFile(f);
          else setRightFile(f);
          setPickerTarget(null);
        }}
      />
    </div>
  );
}

function PreviewPane({ file }: { file: CloudStorageFile | null }) {
  if (!file) {
    return (
      <div className="flex h-64 items-center justify-center rounded-lg border-2 border-dashed border-gray-200 text-sm text-gray-400">
        No file selected
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      <div className="border-b border-gray-100 px-4 py-2">
        <p className="truncate text-xs font-medium text-gray-600">
          {file.name}
        </p>
      </div>
      <div className="overflow-auto p-2">
        <table className="w-full text-xs">
          <thead>
            <tr className="bg-gray-50">
              {["Date", "Description", "Debit", "Credit", "Balance"].map(
                (h) => (
                  <th
                    key={h}
                    className="border-b border-gray-200 px-3 py-2 text-left font-medium text-gray-500"
                  >
                    {h}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {MOCK_GRID_ROWS.map((row, i) => (
              <tr key={i} className="hover:bg-blue-50/50">
                {row.map((cell, j) => (
                  <td
                    key={j}
                    className="border-b border-gray-100 px-3 py-1.5 text-gray-700"
                  >
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

const MOCK_GRID_ROWS = [
  ["2026-01-02", "Opening Balance", "", "", "500,000"],
  ["2026-01-05", "TRANSFER TO ABC CO", "15,000", "", "485,000"],
  ["2026-01-08", "DEPOSIT FROM CLIENT X", "", "25,000", "510,000"],
  ["2026-01-10", "PAYMENT XYZ SUPPLIES", "8,500", "", "501,500"],
  ["2026-01-15", "SALARY TRANSFER", "120,000", "", "381,500"],
];
