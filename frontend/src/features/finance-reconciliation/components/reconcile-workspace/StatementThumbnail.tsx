import { useEffect, useState } from "react";
import * as XLSX from "xlsx";

interface StatementThumbnailProps {
  file: File;
}

const MAX_ROWS = 8;
const MAX_COLS = 6;

export function StatementThumbnail({ file }: StatementThumbnailProps) {
  const [rows, setRows] = useState<string[][] | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setRows(null);
    setError(false);

    file
      .arrayBuffer()
      .then((buffer) => {
        if (cancelled) return;
        const workbook = XLSX.read(buffer, { type: "array" });
        const firstSheetName = workbook.SheetNames[0];
        const sheet = workbook.Sheets[firstSheetName];
        const raw = XLSX.utils.sheet_to_json<unknown[]>(sheet, { header: 1 });
        const trimmed = raw
          .slice(0, MAX_ROWS)
          .map((row) =>
            (row as unknown[])
              .slice(0, MAX_COLS)
              .map((cell) => (cell === undefined || cell === null ? "" : String(cell)))
          );
        setRows(trimmed);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      });

    return () => {
      cancelled = true;
    };
  }, [file]);

  return (
    <div className="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-900">Original 銀行結單</h3>
        <span className="rounded-full bg-gray-100 px-2 py-0.5 text-[11px] font-medium text-gray-500">
          from .xlsx
        </span>
      </div>

      <div className="overflow-hidden rounded-lg border border-gray-200">
        {error && (
          <div className="p-4 text-center text-xs text-gray-400">
            Couldn't preview this file
          </div>
        )}
        {!error && !rows && (
          <div className="p-4 text-center text-xs text-gray-400">Loading preview…</div>
        )}
        {!error && rows && (
          <table className="w-full border-collapse text-[11px] leading-snug">
            <tbody>
              {rows.map((row, r) => (
                <tr key={r}>
                  {row.map((cell, c) => (
                    <td
                      key={c}
                      className="truncate border border-gray-100 px-1.5 py-1 text-gray-600"
                      style={{ maxWidth: 80 }}
                    >
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
