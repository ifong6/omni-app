"""
Batch Manager — tracks multi-file pipeline batches.

Groups uploaded files into a batch, tracks per-job status,
and coordinates doc_type-level aggregation after all jobs finish.
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Plain global dict — no TTL for POC
_batches: Dict[str, "BatchRecord"] = {}


@dataclass
class BatchRecord:
    batch_id: str
    job_ids: List[str]
    doc_type_groups: Dict[str, List[str]]  # doc_type → [job_ids]
    status: str = "detecting"  # detecting | running | completed | completed_with_errors
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    aggregated_doc_types: set = field(default_factory=set)


def create_batch(
    job_ids: List[str],
    doc_type_groups: Dict[str, List[str]],
) -> BatchRecord:
    batch_id = str(uuid.uuid4())
    record = BatchRecord(
        batch_id=batch_id,
        job_ids=job_ids,
        doc_type_groups=doc_type_groups,
    )
    _batches[batch_id] = record
    logger.info(
        "[BATCH] Created batch %s: %d jobs, groups=%s",
        batch_id, len(job_ids), list(doc_type_groups.keys()),
    )
    return record


def get_batch(batch_id: str) -> Optional[BatchRecord]:
    return _batches.get(batch_id)


def update_batch_status(batch_id: str, status: str) -> None:
    record = _batches.get(batch_id)
    if record:
        record.status = status
        logger.info("[BATCH] %s status → %s", batch_id, status)


def mark_doc_type_aggregated(batch_id: str, doc_type: str) -> None:
    record = _batches.get(batch_id)
    if record:
        record.aggregated_doc_types.add(doc_type)
