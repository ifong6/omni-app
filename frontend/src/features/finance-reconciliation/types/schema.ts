export type SheetRole = "bankbook" | "statement" | "ledger" | "unknown";

export interface ColumnMapping {
  sourceHeader: string;
  canonicalKey: string;
  columnIndex: number;
  dataType: "string" | "decimal" | "date" | "integer";
  confidence: number;
}

export interface MappingTemplate {
  name: string;
  formatFamily: string;
  sheetRole: SheetRole;
  columns: ColumnMapping[];
  headerRowIndex: number;
  dataStartRow: number;
  fingerprintHeaders: string[];
}
