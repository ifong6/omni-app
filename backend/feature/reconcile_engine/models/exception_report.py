"""ExceptionReport — a single discrepancy with its explanation and audit trail."""

from enum import Enum
from typing import Optional
from pydantic import BaseModel

from feature.reconcile_engine.models.transaction import Transaction


class IssueType(str, Enum):
    FEE_OR_ROUNDING = "FEE_OR_ROUNDING"
    DELAYED_ENTRY = "DELAYED_ENTRY"
    MISSING_IN_EXCEL = "MISSING_IN_EXCEL"
    MISSING_IN_BANK = "MISSING_IN_BANK"
    DUPLICATE_RECORD = "DUPLICATE_RECORD"
    DESCRIPTION_MISMATCH = "DESCRIPTION_MISMATCH"


class AuditAction(str, Enum):
    CONFIRM = "CONFIRM"
    CREATE_RULE = "CREATE_RULE"
    ASSIGN = "ASSIGN"
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    REQUEST_DOCS = "REQUEST_DOCS"
    ESCALATE = "ESCALATE"


class ExceptionReport(BaseModel):
    id: str = ""
    transaction: Transaction
    issue_type: IssueType
    explanation: str = ""
    suggested_action: str = ""
    audit_action: Optional[AuditAction] = None
    audit_reasoning: Optional[str] = None
    audited_by: Optional[str] = None
    audited_at: Optional[str] = None
    status: str = "OPEN"
    ai_fixable: bool = False
    match_result_id: str = ""
