import type { ReconcileJob, ReconcilePlan, MatchResult } from "../types";

export const MOCK_PLAN: ReconcilePlan = {
  month: "2026-01",
  bankbookFile: "Bankbook_2026.xlsx",
  bankbookSheet: "Jan",
  statementFile: "Statement_Jan_2026.xlsx",
  statementSheet: "Sheet1",
  estimatedRows: 156,
};

export const MOCK_FINDINGS: MatchResult[] = [
  {
    matchType: "exact",
    bankbookRow: {
      _row_index: 4,
      transaction_date: "2026-01-05",
      description: "TRANSFER TO ABC CO",
      debit_amount: 15000.0,
      balance: 485000.0,
    },
    statementRow: {
      _row_index: 3,
      transaction_date: "2026-01-05",
      description: "TRANSFER TO ABC CO",
      debit_amount: 15000.0,
    },
    confidence: 1.0,
    matchedFields: ["debit_amount", "transaction_date"],
    discrepancyFields: [],
    citations: [
      { fileName: "Bankbook_2026.xlsx", sheet: "Jan", rowIndexes: [4] },
      { fileName: "Statement_Jan_2026.xlsx", sheet: "Sheet1", rowIndexes: [3] },
    ],
  },
  {
    matchType: "fuzzy",
    bankbookRow: {
      _row_index: 12,
      transaction_date: "2026-01-10",
      description: "PAYMENT XYZ SUPPLIES",
      debit_amount: 8500.0,
      balance: 476500.0,
    },
    statementRow: {
      _row_index: 11,
      transaction_date: "2026-01-10",
      description: "XYZ SUPPLIES PAYMENT",
      debit_amount: 8500.0,
    },
    confidence: 0.82,
    matchedFields: ["description"],
    discrepancyFields: [],
    citations: [
      { fileName: "Bankbook_2026.xlsx", sheet: "Jan", rowIndexes: [12] },
      { fileName: "Statement_Jan_2026.xlsx", sheet: "Sheet1", rowIndexes: [11] },
    ],
  },
  {
    matchType: "bankbook_only",
    bankbookRow: {
      _row_index: 25,
      transaction_date: "2026-01-18",
      description: "BANK CHARGE",
      debit_amount: 350.0,
      balance: 472150.0,
    },
    statementRow: null,
    confidence: 0.0,
    matchedFields: [],
    discrepancyFields: ["debit_amount"],
    citations: [
      { fileName: "Bankbook_2026.xlsx", sheet: "Jan", rowIndexes: [25] },
    ],
  },
  {
    matchType: "statement_only",
    bankbookRow: null,
    statementRow: {
      _row_index: 30,
      transaction_date: "2026-01-22",
      description: "DIRECT DEBIT INSURANCE",
      debit_amount: 12000.0,
    },
    confidence: 0.0,
    matchedFields: [],
    discrepancyFields: ["debit_amount"],
    citations: [
      { fileName: "Statement_Jan_2026.xlsx", sheet: "Sheet1", rowIndexes: [30] },
    ],
  },
];

export const MOCK_JOB: ReconcileJob = {
  id: "job-mock-001",
  status: "completed",
  plan: MOCK_PLAN,
  summary: {
    exactMatches: 48,
    fuzzyMatches: 5,
    bankbookOnly: 2,
    statementOnly: 1,
  },
  findings: MOCK_FINDINGS,
  createdAt: "2026-02-18T10:00:00Z",
  updatedAt: "2026-02-18T10:01:23Z",
};
