import type { BankStatementExtraction } from "../../types/statementExtraction";
import type { ReconciliationResult } from "../../types/reconciliationResult";
import { isLowConfidenceTransaction } from "../../utils/flaggedTransactions";

export type ReconcileAgentMessage =
  | { kind: "agent-text"; en: string; zh?: string }
  | { kind: "file-attachment"; fileName: string; subtitle: string }
  | { kind: "user-text"; text: string }
  | { kind: "tool-call"; label: string; result: string };

export const CONFIRM_QUICK_REPLY = "Yes, reconcile.";

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatAmount(value: number): string {
  return value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** Auto-played immediately on file drop — no backend dependency. */
export function buildPreParseMessages(file: File): ReconcileAgentMessage[] {
  return [
    {
      kind: "file-attachment",
      fileName: file.name,
      subtitle: formatFileSize(file.size),
    },
    {
      kind: "agent-text",
      en: "Got it. Reading the statement row by row, verbatim…",
      zh: "正在逐行讀取結單。",
    },
  ];
}

/** Built from the real parsed statement once the backend call resolves. */
export function buildConfirmationMessages(
  extraction: BankStatementExtraction
): ReconcileAgentMessage[] {
  const rowCount = extraction.transactions.length;
  const totalDeposit = extraction.transactions.reduce((sum, t) => sum + (t.deposit || 0), 0);
  const totalWithdrawal = extraction.transactions.reduce((sum, t) => sum + (t.withdrawal || 0), 0);
  const currency = extraction.currency || "MOP";
  const source = extraction.bank_name ? ` from ${extraction.bank_name}` : "";

  const flaggedNames = extraction.transactions.filter(isLowConfidenceTransaction);

  const importedLine = flaggedNames.length
    ? `✓ ${rowCount} rows imported${source}. ${flaggedNames.length} row${flaggedNames.length > 1 ? "s" : ""} flagged for you to check (missing counterparty name).`
    : `✓ ${rowCount} rows imported${source}.`;

  return [
    { kind: "agent-text", en: importedLine },
    {
      kind: "agent-text",
      en: `Want me to reconcile ${currency} ${formatAmount(totalDeposit)} in and ${currency} ${formatAmount(totalWithdrawal)} out? I'll match your ${rowCount} rows against the quotations, invoices and receipts in your database, then flag anything needing review.`,
    },
  ];
}

/** Shown immediately once the user confirms — precedes the real reconcile call. */
export const PROCESSING_MESSAGE: ReconcileAgentMessage = {
  kind: "agent-text",
  en: "On it — running the reconciliation.",
};

/** Groups identical reason strings together as "xN {reason}" instead of repeating
 * the same line once per matching transaction. */
function groupReasons(reasons: string[]): string[] {
  const counts = new Map<string, number>();
  for (const reason of reasons) {
    counts.set(reason, (counts.get(reason) ?? 0) + 1);
  }
  return [...counts.entries()].map(([reason, count]) =>
    count > 1 ? `• x${count} ${reason}` : `• ${reason}`
  );
}

/** Built from the real matching result once the backend call resolves. */
export function buildResultMessages(result: ReconciliationResult): ReconcileAgentMessage[] {
  const clearedReasons = groupReasons(
    result.matches
      .filter((m) => m.category === "matched_invoice" || m.category === "matched_batch")
      .map((m) => m.reason)
  );
  const internalTransferCount = result.matches.filter(
    (m) => m.category === "internal_transfer"
  ).length;
  const reviewReasons = groupReasons(
    result.matches
      .filter((m) => m.category === "awaiting_receipt" || m.category === "no_match")
      .map((m) => m.reason)
  );

  const lines: string[] = [
    `Reconciliation complete. ${result.cleared_count} of ${result.total_rows} rows cleared automatically:`,
    ...clearedReasons,
  ];
  if (internalTransferCount > 0) {
    lines.push(`• ${internalTransferCount} internal transfer${internalTransferCount > 1 ? "s" : ""} / salary (no doc needed)`);
  }

  if (result.review_count > 0) {
    lines.push("", `${result.review_count} row${result.review_count > 1 ? "s" : ""} need your review 待覆核:`, ...reviewReasons);
  }

  if (result.narrative) {
    lines.push("", result.narrative);
  }

  return [
    {
      kind: "tool-call",
      label: "scan_documents()",
      result: `${result.invoices_scanned} invoices, ${result.receipts_scanned} receipts`,
    },
    {
      kind: "tool-call",
      label: "match_transactions()",
      result: `${result.total_rows} rows processed`,
    },
    {
      kind: "tool-call",
      label: "flag_exceptions()",
      result: `${result.review_count} need review`,
    },
    { kind: "agent-text", en: lines.join("\n") },
  ];
}
