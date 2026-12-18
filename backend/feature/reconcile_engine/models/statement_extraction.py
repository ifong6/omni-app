"""Structured output schema for LLM-based bank statement extraction."""

from typing import List, Optional
from pydantic import BaseModel, Field


class Transaction(BaseModel):
    date: str = Field(description="Transaction date normalized to YYYY-MM-DD")
    type: Optional[str] = None
    counterparty_name: Optional[str] = None
    counterparty_account: Optional[str] = None
    withdrawal: float = 0.0
    deposit: float = 0.0
    balance: Optional[float] = None
    remarks: Optional[str] = None


class BankStatementExtraction(BaseModel):
    bank_name: Optional[str] = None
    client_name: Optional[str] = None
    account_number: Optional[str] = None
    currency: Optional[str] = None
    period_start: Optional[str] = Field(default=None, description="First day the statement covers (查詢記錄範圍 / "
                                        "statement period), YYYY-MM-DD; null if not shown")
    period_end: Optional[str] = Field(default=None, description="Last day the statement covers, YYYY-MM-DD; null if not shown")
    transactions: List[Transaction] = Field(default_factory=list)
