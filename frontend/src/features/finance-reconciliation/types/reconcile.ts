export type ReconcileStatus =
  | "planned"
  | "confirmed"
  | "running"
  | "completed"
  | "failed";

export type MatchType = "exact" | "fuzzy" | "bankbook_only" | "statement_only";

export interface Citation {
  fileName: string;
  sheet: string;
  rowIndexes: number[];
  openUrl?: string;
}

export interface MatchResult {
  matchType: MatchType;
  bankbookRow: Record<string, unknown> | null;
  statementRow: Record<string, unknown> | null;
  confidence: number;
  matchedFields: string[];
  discrepancyFields: string[];
  citations: Citation[];
}

export interface ReconcilePlan {
  month: string;
  accountId?: string;
  bankbookFile: string;
  bankbookSheet: string;
  statementFile: string;
  statementSheet: string;
  estimatedRows: number;
}

export interface ReconcileSummary {
  exactMatches: number;
  fuzzyMatches: number;
  bankbookOnly: number;
  statementOnly: number;
}

export interface ReconcileJob {
  id: string;
  status: ReconcileStatus;
  plan: ReconcilePlan | null;
  summary: ReconcileSummary | null;
  findings: MatchResult[];
  createdAt: string;
  updatedAt: string;
  errorMessage?: string;
}
