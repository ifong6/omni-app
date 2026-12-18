export interface Transaction {
  date: string;
  type?: string | null;
  counterparty_name?: string | null;
  counterparty_account?: string | null;
  withdrawal: number;
  deposit: number;
  balance?: number | null;
  remarks?: string | null;
}

export interface BankStatementExtraction {
  bank_name?: string | null;
  client_name?: string | null;
  account_number?: string | null;
  currency?: string | null;
  transactions: Transaction[];
}
