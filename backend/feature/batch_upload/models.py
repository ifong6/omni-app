"""Pydantic v2 models for batch upload request/response shapes."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ── LLM extraction models (defined once, shared across all detections) ──

class DocNumberSegment(BaseModel):
    """A single segment of a document number pattern."""
    role: str = Field(
        description="One of: prefix, year, sequence, job_ref, revision, custom",
    )
    value: str = Field(
        default="",
        description="The literal value for prefix/custom segments (e.g. 'Q', 'INV'). "
                    "MUST be empty string for dynamic segments (year, sequence, revision, job_ref). "
                    "Do NOT put the example numeric value here.",
    )
    padding: int = Field(
        default=0,
        description="Zero-padding width for numeric segments (e.g. 2 for '01'-'99'). "
                    "0 for non-numeric.",
    )
    separator_after: str = Field(
        default="",
        description="The separator character after this segment (e.g. '-', '/', '.'). "
                    "Empty if none.",
    )


class ExtractedDocInfo(BaseModel):
    """Extracted document number and company name from a document."""
    doc_number_label: str = Field(
        default="",
        description="The label of the document number field exactly as written",
    )
    doc_number_value: str = Field(
        default="",
        description="The document number value exactly as written",
    )
    company_name: str = Field(
        default="",
        description="The issuing company/business name",
    )
    has_doc_number: bool = Field(
        default=False,
        description="Whether a document number was found",
    )
    format_pattern: str = Field(
        default="",
        description="The format pattern string, e.g. "
                    "'Q-{job_ref}-{year}-{sequence:2d}-{revision:1d}'",
    )
    segments: list[DocNumberSegment] = Field(
        default_factory=list,
        description="Decomposed segments of the document number",
    )
    explanation: str = Field(
        default="",
        description="2-3 sentence explanation of each segment's role "
                    "and the overall pattern",
    )


# ── API response models ──

class DetectJobResult(BaseModel):
    job_id: str
    detected_doc_type: str
    detected_numbering: Dict[str, Any]
    suggested_template_name: str
    original_filename: str


class DetectResponse(BaseModel):
    batch_id: str
    jobs: List[DetectJobResult]
    errors: Optional[List[Dict[str, str]]] = None


class ConfirmJobInput(BaseModel):
    job_id: str
    template_name: str
    numbering: Optional[Dict[str, Any]] = None


class ConfirmRequest(BaseModel):
    batch_id: str
    jobs: List[ConfirmJobInput]


class BatchProgressDetail(BaseModel):
    completed: int
    running: int
    failed: int
    total: int


class BatchJobStatus(BaseModel):
    job_id: str
    doc_type: Optional[str] = None
    template_name: Optional[str] = None
    status: str
    current_step: str = ""
    error: Optional[str] = None


class BatchStatusResponse(BaseModel):
    batch_id: str
    status: str
    progress: BatchProgressDetail
    jobs: List[BatchJobStatus]
