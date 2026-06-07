from __future__ import annotations

import asyncio
import logging
import shutil
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from feature.document_template_parser.pipeline import run_full
from feature.document_template_parser.services.job_manager import job_manager, JobStatus
from feature.document_template_parser.config.settings import settings

logger = logging.getLogger(__name__)



def extract_template_v3(
    pdf_path: Path,
    user_id: str,
    doc_type: str = "quotation",
    template_name: Optional[str] = None,
    original_name: Optional[str] = None,
    override_numbering_rules: Optional[Dict[str, Any]] = None,
    skip_aggregation: bool = False,
    source_type: str = "pdf",
    job_id: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    """
    Start the V3 pipeline in a background thread.

    Returns immediately with a job_id (HTTP 202). The frontend polls
    GET /api/templates/jobs/{job_id} for status updates.

    Args:
        source_type: "pdf" or "xlsx" — determines which pipeline branch to use.
        job_id: Optional pre-assigned job ID (e.g. from detect phase) to reuse.
    """
    if not pdf_path.exists():
        return {"error": f"Source file not found: {pdf_path}"}, 404

    job_id = job_id or str(uuid.uuid4())

    # Persistent output dir (survives beyond this request)
    output_dir = settings.STORAGE_ROOT / job_id
    output_dir.mkdir(parents=True, exist_ok=True)

    # Copy source file to persistent location (caller's temp file may be cleaned up)
    source_ext = pdf_path.suffix or f".{source_type}"
    persistent_source = output_dir / f"source{source_ext}"
    shutil.copy2(str(pdf_path), str(persistent_source))

    # Register job in job_manager
    job_manager.create_job(job_id)

    def _run_pipeline():
        try:
            job_manager.update_job(
                job_id, status=JobStatus.PROCESSING, current_step="preprocess",
            )
            results = asyncio.run(run_full(
                persistent_source,
                output_dir,
                template_name=template_name,
                override_numbering_rules=override_numbering_rules,
                job_id=job_id,
                skip_aggregation=skip_aggregation,
                source_type=source_type,
            ))

            if not results or not results.get("steps"):
                job_manager.update_job(
                    job_id, status=JobStatus.FAILED,
                    error="Pipeline produced no results.",
                )
                return

            result_jsx = results.get("result_jsx")
            result_schema = results.get("result_schema")
            classified_doc_type = results.get("doc_type", doc_type)

            if not result_jsx:
                job_manager.update_job(
                    job_id, status=JobStatus.FAILED,
                    error="Pipeline did not produce JSX.",
                )
                return

            job_manager.update_job(
                job_id,
                status=JobStatus.COMPLETED,
                current_step="done",
                result_jsx=result_jsx,
                result_schema=result_schema,
                doc_type=classified_doc_type,
            )
            logger.info("Pipeline completed: job_id=%s", job_id)

        except Exception as exc:
            logger.exception("Background pipeline failed for job %s", job_id)
            # Include the failed step so the frontend can show which phase failed
            current_job = job_manager.get_job(job_id)
            failed_step = current_job.current_step if current_job else "unknown"
            job_manager.update_job(
                job_id, status=JobStatus.FAILED,
                error={
                    "detail": str(exc),
                    "step": failed_step,
                },
            )
        finally:
            pass

    thread = threading.Thread(target=_run_pipeline, daemon=True, name=f"pipeline-{job_id[:8]}")
    thread.start()

    return {"job_id": job_id, "status": "pending"}, 202
