"""REST API DTOs for the reconciliation endpoints."""

from typing import Any, Generic, List, Optional, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")


class ApiEnvelope(BaseModel, Generic[T]):
    request_id: str = ""
    timestamp: str = ""
    data: Optional[T] = None
    error: Optional[str] = None


class SummaryResponse(BaseModel):
    run_id: str
    total_records: int = 0
    matched_count: int = 0
    amount_diff_count: int = 0
    unmatched_count: int = 0
    match_rate: float = 0.0
    total_exceptions: int = 0
    open_exceptions: int = 0
    resolved_exceptions: int = 0
    resolution_rate: float = 0.0
    ai_fixable_count: int = 0
    issue_breakdown: dict = Field(default_factory=dict)


class TodoItem(BaseModel):
    exception_id: str
    issue_type: str
    description: str = ""
    ai_fixable: bool = False
    transaction_date: str = ""
    transaction_amount: float = 0.0


class ExceptionListResponse(BaseModel):
    items: List[Any] = Field(default_factory=list)
    total: int = 0


class ActionRequest(BaseModel):
    action: str
    performed_by: str
    reasoning: str = ""


class ActionResponse(BaseModel):
    exception_id: str
    new_status: str
    action: str


class BulkActionRequest(BaseModel):
    exception_ids: List[str]
    action: str
    performed_by: str
    reasoning: str = ""
    ai_fixable_only: bool = True


class BulkActionResponse(BaseModel):
    results: List[dict] = Field(default_factory=list)


class AuditLogListResponse(BaseModel):
    items: List[Any] = Field(default_factory=list)
