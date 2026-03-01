"""Ingestion metadata — captures parsing telemetry per file."""

from typing import List, Optional
from pydantic import BaseModel, Field


class ParseError(BaseModel):
    row_index: int
    column: str
    raw_value: str
    error: str


class IngestionMetadata(BaseModel):
    file_id: str = ""
    file_name: str = ""
    source: str = ""
    upload_time: str = ""
    detected_columns: List[str] = Field(default_factory=list)
    row_count: int = 0
    transaction_count: int = 0
    parse_errors: List[ParseError] = Field(default_factory=list)
    llm_model_used: str = ""
    extraction_duration_ms: int = 0
