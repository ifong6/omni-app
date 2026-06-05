"""
Core batch upload orchestration.

Handles parallel file detection, pipeline dispatch, batch monitoring,
and schema aggregation for 1+ file uploads through a unified API.
"""
from __future__ import annotations

import contextvars
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from shared.constants import BATCH_MAX_WORKERS, DEFAULT_DOC_TYPE, TEMPLATE_STORAGE_DIR
from feature.document_template_parser.services.batch_manager import (
    create_batch, get_batch, update_batch_status, mark_doc_type_aggregated,
)
from feature.document_template_parser.services.job_manager import job_manager, JobStatus
from api.services.template_parser_v3_service import extract_template_v3
from api.utils import cleanup_file

from .detection import NUMBERING_JOBS_CACHE, evict_expired_jobs, detect_single_file
from .logging_context import (
    get_batch_logger, batch_id_var, job_id_var, file_index_var, filename_var,
)

logger = get_batch_logger(__name__)


def detect_files(
    file_temps: List[Tuple[Path, str]],
    user_id: str,
) -> Tuple[str, List[Dict[str, Any]], List[Dict[str, str]]]:
    """
    Run Stage 1 detection on 1+ files in parallel.

    Args:
        file_temps: List of (temp_path, original_filename) tuples.
        user_id: UUID of the requesting user.

    Returns:
        (batch_id, results_list, errors_list)
    """
    evict_expired_jobs()

    results: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []

    max_detection_workers = min(len(file_temps), 5)

    with ThreadPoolExecutor(max_workers=max_detection_workers) as pool:
        future_to_file: Dict[Any, Tuple[Path, str, int]] = {}

        for idx, (temp_path, filename) in enumerate(file_temps):
            ctx = contextvars.copy_context()

            def _detect(
                tp: Path = temp_path,
                fn: str = filename,
                i: int = idx,
            ) -> Dict[str, Any]:
                file_index_var.set(i)
                filename_var.set(fn)
                return detect_single_file(tp, fn, user_id, total_files=len(file_temps))

            future = pool.submit(ctx.run, _detect)
            future_to_file[future] = (temp_path, filename, idx)

        for future in as_completed(future_to_file):
            temp_path, filename, idx = future_to_file[future]
            try:
                result = future.result()
                results.append(result)
            except Exception as e:
                logger.warning("Detection failed for %s: %s", filename, e)
                errors.append({"filename": filename, "error": str(e)})
                cleanup_file(temp_path)

    # Group by doc_type for batch record
    doc_type_groups: Dict[str, List[str]] = defaultdict(list)
    job_ids: List[str] = []
    for r in results:
        doc_type_groups[r["detected_doc_type"]].append(r["job_id"])
        job_ids.append(r["job_id"])

    batch = create_batch(job_ids, dict(doc_type_groups))

    logger.info(
        "Batch detect complete: batch_id=%s, %d detected, %d errors",
        batch.batch_id, len(results), len(errors),
    )

    return batch.batch_id, results, errors


def complete_batch(
    batch_id: str,
    jobs_input: List[Dict[str, Any]],
) -> None:
    """
    Stage 2: Validate, pop jobs from cache, launch pipelines, start monitor.

    Args:
        batch_id: UUID of the batch (from detect_files).
        jobs_input: List of dicts with job_id, template_name, numbering (optional).

    Raises:
        KeyError: If batch or job not found.
        ValueError: If validation fails (duplicate names, missing fields).
    """
    batch = get_batch(batch_id)
    if not batch:
        raise KeyError(f"Batch {batch_id} not found")

    _validate_template_names(jobs_input)
    update_batch_status(batch_id, "running")

    doc_type_job_ids: Dict[str, List[str]] = {}
    is_batch = len(jobs_input) > 1

    for ji in jobs_input:
        job_id = ji["job_id"]
        confirmed_name = ji.get("template_name", "").strip()
        confirmed_numbering = ji.get("numbering")

        job = NUMBERING_JOBS_CACHE.pop(job_id, None)
        if not job:
            logger.error(
                "Job %s missing from cache after validation — skipped. "
                "Possible race condition (TTL expired between validate and pop).",
                job_id,
            )
            continue

        source_path_raw = job.get("source_path")
        source_path = Path(source_path_raw) if isinstance(source_path_raw, str) else source_path_raw
        source_type = job.get("source_type", "pdf")
        doc_type = job.get("doc_type", DEFAULT_DOC_TYPE)
        if confirmed_numbering:
            # Frontend sends a bare rule object; wrap it in a field-keyed dict
            # so downstream pipeline functions can iterate by field name.
            from feature.batch_upload.detection import _DOC_TYPE_TO_FIELD_KEY
            field_key = _DOC_TYPE_TO_FIELD_KEY.get(doc_type, "reference_number")
            override_rules = {field_key: confirmed_numbering}
        else:
            override_rules = job.get("detected_numbering")

        logger.info(
            "Launching pipeline: job_id=%s, template=%s, doc_type=%s, source_type=%s",
            job_id, confirmed_name, doc_type, source_type,
        )

        payload, _status = extract_template_v3(
            pdf_path=source_path,
            user_id=job["user_id"],
            doc_type=doc_type,
            template_name=confirmed_name,
            original_name=job.get("original_filename"),
            override_numbering_rules=override_rules,
            skip_aggregation=is_batch,
            source_type=source_type,
            job_id=job_id,
        )

        pipeline_job_id = payload.get("job_id", job_id)
        doc_type_job_ids.setdefault(doc_type, []).append(pipeline_job_id)

    # Start background monitor thread
    _start_batch_monitor(batch_id, batch, doc_type_job_ids)


def _validate_template_names(jobs_input: List[Dict[str, Any]]) -> None:
    """Check for duplicate names and conflicts with existing storage."""
    name_by_doctype: Dict[str, set] = {}
    for ji in jobs_input:
        job = NUMBERING_JOBS_CACHE.get(ji["job_id"])
        if not job:
            raise KeyError(f"Job {ji['job_id']} expired or not found")
        dt = job.get("doc_type", "others")
        name = ji.get("template_name", "").strip()
        if not name:
            raise ValueError(f"Template name required for job {ji['job_id']}")
        name_by_doctype.setdefault(dt, set())
        if name in name_by_doctype[dt]:
            raise ValueError(
                f"Duplicate template name '{name}' for doc_type '{dt}'"
            )
        existing_jsx = TEMPLATE_STORAGE_DIR / dt / f"{name}.jsx"
        if existing_jsx.is_file():
            raise ValueError(f"Template '{name}' already exists for {dt}")
        name_by_doctype[dt].add(name)


def _start_batch_monitor(
    batch_id: str,
    batch: Any,
    doc_type_job_ids: Dict[str, List[str]],
) -> None:
    """Background thread: monitor jobs, trigger aggregation per doc_type, finalize."""

    def _monitor() -> None:
        from feature.document_template_parser.services.template_aggregator import (
            aggregate_schemas,
        )

        batch_id_var.set(batch_id)
        pending_groups = dict(doc_type_job_ids)

        while pending_groups:
            time.sleep(3)
            for dt, jids in list(pending_groups.items()):
                all_terminal = all(
                    (rec := job_manager.get_job(jid)) is not None
                    and rec.status in (JobStatus.COMPLETED, JobStatus.FAILED)
                    or (rec is None and jid not in NUMBERING_JOBS_CACHE)
                    for jid in jids
                )
                if all_terminal:
                    try:
                        aggregate_schemas(dt)
                        mark_doc_type_aggregated(batch_id, dt)
                        logger.info("Aggregated doc_type=%s", dt)
                    except Exception as e:
                        logger.error("Aggregation failed for %s: %s", dt, e)
                    del pending_groups[dt]

        # Determine final batch status
        has_errors = any(
            (rec := job_manager.get_job(jid)) is not None
            and rec.status == JobStatus.FAILED
            for jid in batch.job_ids
        )
        final_status = "completed_with_errors" if has_errors else "completed"
        update_batch_status(batch_id, final_status)
        logger.info("Batch %s -> %s", batch_id, final_status)

    monitor = threading.Thread(
        target=_monitor, daemon=True,
        name=f"batch-monitor-{batch_id[:8]}",
    )
    monitor.start()


def get_batch_status(batch_id: str) -> Optional[Dict[str, Any]]:
    """
    Build status response for a batch.

    Returns dict matching BatchStatusResponse shape, or None if not found.
    """
    batch = get_batch(batch_id)
    if not batch:
        return None

    jobs_status: List[Dict[str, Any]] = []
    completed = running = failed = 0

    for job_id in batch.job_ids:
        job_rec = job_manager.get_job(job_id)

        if not job_rec:
            cached = NUMBERING_JOBS_CACHE.get(job_id)
            jobs_status.append({
                "job_id": job_id,
                "doc_type": cached.get("doc_type") if cached else None,
                "template_name": cached.get("template_name") if cached else None,
                "status": "pending",
                "current_step": "",
                "error": None,
            })
            running += 1
            continue

        status_val = job_rec.status.value
        if job_rec.status == JobStatus.COMPLETED:
            completed += 1
        elif job_rec.status == JobStatus.FAILED:
            failed += 1
        else:
            running += 1

        jobs_status.append({
            "job_id": job_id,
            "doc_type": job_rec.doc_type,
            "template_name": "",
            "status": status_val,
            "current_step": job_rec.current_step,
            "error": str(job_rec.error) if job_rec.error else None,
        })

    return {
        "batch_id": batch_id,
        "status": batch.status,
        "progress": {
            "completed": completed,
            "running": running,
            "failed": failed,
            "total": len(batch.job_ids),
        },
        "jobs": jobs_status,
    }
