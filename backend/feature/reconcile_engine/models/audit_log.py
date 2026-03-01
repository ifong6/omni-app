"""AuditLog — records every action taken on an exception."""

from typing import Optional
from pydantic import BaseModel, Field


class AuditLog(BaseModel):
    id: str = ""
    exception_id: str
    action: str
    from_status: str = ""
    to_status: str = ""
    performed_by: str = ""
    performed_at: str = ""
    reasoning: str = ""
    metadata: dict = Field(default_factory=dict)
