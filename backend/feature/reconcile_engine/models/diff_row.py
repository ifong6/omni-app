"""DiffRow — field-level comparison between bank and excel transactions."""

from enum import Enum
from typing import List
from pydantic import BaseModel, Field


class FieldStatus(str, Enum):
    MATCH = "MATCH"
    PARTIAL = "PARTIAL"
    MISMATCH = "MISMATCH"
    MISSING = "MISSING"


class FieldDiff(BaseModel):
    field_name: str
    bank_value: str = ""
    excel_value: str = ""
    status: FieldStatus = FieldStatus.MISSING
    note: str = ""


class DiffRow(BaseModel):
    exception_id: str
    match_result_id: str = ""
    fields: List[FieldDiff] = Field(default_factory=list)
    overall_status: FieldStatus = FieldStatus.MISSING
