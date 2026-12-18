"""Standardized Transaction model — the canonical record used across all engine layers."""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class TransactionType(str, Enum):
    ONLINE_TRANSFER = "ONLINE_TRANSFER"
    CHECK = "CHECK"
    CASH_DEPOSIT = "CASH_DEPOSIT"
    CASH_WITHDRAWAL = "CASH_WITHDRAWAL"
    FEE_DEDUCTION = "FEE_DEDUCTION"
    OTHER = "OTHER"


class Transaction(BaseModel):
    id: str = Field(default="", description="Unique row identifier (auto-generated)")
    date: str = Field(..., description="ISO date YYYY-MM-DD")
    amount: float = Field(..., description="Positive=credit, negative=debit")
    description: str = ""
    source: str = Field(..., description="'bank' or 'excel'")
    transaction_type: TransactionType = TransactionType.OTHER
    counterparty: str = ""
    category: str = ""
    remarks: str = ""
    raw_data: dict = Field(default_factory=dict)
