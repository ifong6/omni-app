"""MatchResult — outcome of pairing a bank transaction with an Excel transaction."""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field

from feature.reconcile_engine.models.transaction import Transaction


class MatchStatus(str, Enum):
    MATCHED = "MATCHED"
    AMOUNT_DIFF = "AMOUNT_DIFF"
    UNMATCHED = "UNMATCHED"


class MatchResult(BaseModel):
    id: str = ""
    bank_tx: Optional[Transaction] = None
    excel_tx: Optional[Transaction] = None
    match_status: MatchStatus = MatchStatus.UNMATCHED
    amount_difference: float = 0.0
    date_offset_days: int = 0
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
