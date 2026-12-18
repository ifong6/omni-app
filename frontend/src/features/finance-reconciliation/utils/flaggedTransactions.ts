import type { Transaction } from "../types/statementExtraction";

/** A transaction is "low-confidence" when the extractor couldn't confidently
 * determine who the counterparty was — shared by the chat panel's flagged-row
 * count and the workspace table's highlighting so they can never disagree. */
export function isLowConfidenceTransaction(t: Transaction): boolean {
  return !t.counterparty_name || !t.counterparty_name.trim();
}
