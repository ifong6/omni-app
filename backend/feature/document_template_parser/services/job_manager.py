"""
Job Manager — in-memory job status tracking for async pipeline execution.
"""
import json
import time
from enum import Enum
from pathlib import Path
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field
from ..config.settings import settings


class JobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    AWAITING_LAYOUT = "awaiting_layout"
    COMPLETED = "completed"
    FAILED = "failed"


class JobRecord(BaseModel):
    job_id: str
    status: JobStatus = JobStatus.PENDING
    current_step: str = ""
    iteration: int = 0
    pixel_match_score: float = 0.0
    pixel_diff_pct: float = 0.0
    error: Optional[str | Dict[str, Any]] = None  # Can be string or structured error dict
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    # Result fields (populated on completion)
    result_jsx: Optional[str] = None
    result_schema: Optional[Dict[str, Any]] = None
    doc_type: Optional[str] = None
    publish_info: Optional[Dict[str, Any]] = None


class JobManager:
    """
    Simple in-memory job store. Also persists status.json to disk
    for each job so it survives restarts (best-effort).
    """

    def __init__(self):
        self._jobs: Dict[str, JobRecord] = {}

    def create_job(self, job_id: str) -> JobRecord:
        record = JobRecord(job_id=job_id)
        self._jobs[job_id] = record
        self._persist(record)
        return record

    def get_job(self, job_id: str) -> Optional[JobRecord]:
        # Check memory first
        if job_id in self._jobs:
            return self._jobs[job_id]
        # Try loading from disk
        return self._load_from_disk(job_id)

    def update_job(
        self,
        job_id: str,
        status: Optional[JobStatus] = None,
        current_step: Optional[str] = None,
        iteration: Optional[int] = None,
        pixel_match_score: Optional[float] = None,
        pixel_diff_pct: Optional[float] = None,
        error: Optional[str | Dict[str, Any]] = None,
        result_jsx: Optional[str] = None,
        result_schema: Optional[Dict[str, Any]] = None,
        doc_type: Optional[str] = None,
        publish_info: Optional[Dict[str, Any]] = None,
    ) -> JobRecord:
        record = self._jobs.get(job_id)
        if not record:
            record = self._load_from_disk(job_id)
        if not record:
            raise KeyError(f"Job {job_id} not found")

        if status is not None:
            record.status = status
        if current_step is not None:
            record.current_step = current_step
        if iteration is not None:
            record.iteration = iteration
        if pixel_match_score is not None:
            record.pixel_match_score = pixel_match_score
        if pixel_diff_pct is not None:
            record.pixel_diff_pct = pixel_diff_pct
        if error is not None:
            record.error = error
        if result_jsx is not None:
            record.result_jsx = result_jsx
        if result_schema is not None:
            record.result_schema = result_schema
        if doc_type is not None:
            record.doc_type = doc_type
        if publish_info is not None:
            record.publish_info = publish_info

        record.updated_at = time.time()
        self._jobs[job_id] = record
        self._persist(record)
        return record

    def _persist(self, record: JobRecord):
        """Write status.json to job storage dir (best-effort)."""
        try:
            job_dir = settings.STORAGE_ROOT / record.job_id
            job_dir.mkdir(parents=True, exist_ok=True)
            status_file = job_dir / "status.json"
            status_file.write_text(record.model_dump_json(indent=2), encoding="utf-8")
        except Exception:
            pass  # Non-critical, in-memory is primary

    def _load_from_disk(self, job_id: str) -> Optional[JobRecord]:
        """Try to recover a job from disk."""
        try:
            status_file = settings.STORAGE_ROOT / job_id / "status.json"
            if status_file.exists():
                record = JobRecord.model_validate_json(status_file.read_text(encoding="utf-8"))
                self._jobs[job_id] = record
                return record
        except Exception:
            pass
        return None


# Global singleton
job_manager = JobManager()
