export type MatchCategory =
  | "matched_invoice"
  | "matched_batch"
  | "internal_transfer"
  | "awaiting_receipt"
  | "no_match";

export interface TransactionMatch {
  date: string;
  amount: number;
  direction: "in" | "out";
  counterparty_name?: string | null;
  category: MatchCategory;
  reason: string;
  matched_invoice_nos: string[];
}

export interface ReconciliationResult {
  total_rows: number;
  cleared_count: number;
  review_count: number;
  invoices_scanned: number;
  receipts_scanned: number;
  matches: TransactionMatch[];
  narrative: string;
}
