"""
Batch Manager — tracks multi-file pipeline batches.

Groups uploaded files into a batch, tracks per-job status,
and coordinates doc_type-level aggregation after all jobs finish.

Batch records are persisted to disk so they survive Flask debug-mode restarts.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from shared.constants import BATCH_RECORDS_DIR

logger = logging.getLogger(__name__)

_BATCH_TTL_SECONDS = 1800  # 30 minutes


@dataclass
class BatchRecord:
    batch_id: str
    job_ids: List[str]
    doc_type_groups: Dict[str, List[str]]  # doc_type → [job_ids]
    status: str = "detecting"  # detecting | running | completed | completed_with_errors
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    aggregated_doc_types: set = field(default_factory=set)


# ── Disk-backed batch cache ──


class _DiskBackedBatchCache:
    """Dict-like cache backed by per-batch JSON files.

    Survives Flask debug-mode restarts by persisting each entry to disk.
    Mirrors the DiskBackedJobCache pattern in batch_upload/detection.py.
    """

    def __init__(self, cache_dir: Path):
        self._dir = cache_dir
        self._dir.mkdir(parents=True, exist_ok=True)
        self._mem: Dict[str, BatchRecord] = {}
        self._load_from_disk()

    def _batch_path(self, batch_id: str) -> Path:
        return self._dir / f"{batch_id}.json"

    @staticmethod
    def _serialize(record: BatchRecord) -> Dict[str, Any]:
        return {
            "batch_id": record.batch_id,
            "job_ids": record.job_ids,
            "doc_type_groups": record.doc_type_groups,
            "status": record.status,
            "created_at": record.created_at.isoformat(),
            "aggregated_doc_types": list(record.aggregated_doc_types),
            "expires_at": time.time() + _BATCH_TTL_SECONDS,
        }

    @staticmethod
    def _deserialize(data: Dict[str, Any]) -> BatchRecord:
        return BatchRecord(
            batch_id=data["batch_id"],
            job_ids=data["job_ids"],
            doc_type_groups=data["doc_type_groups"],
            status=data.get("status", "detecting"),
            created_at=datetime.fromisoformat(data["created_at"]),
            aggregated_doc_types=set(data.get("aggregated_doc_types", [])),
        )

    def _load_from_disk(self) -> None:
        now = time.time()
        for fp in self._dir.glob("*.json"):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                if data.get("expires_at", 0) < now:
                    fp.unlink(missing_ok=True)
                    continue
                record = self._deserialize(data)
                self._mem[record.batch_id] = record
            except Exception:
                logger.warning("Failed to load batch cache file %s — skipping", fp.name)
        if self._mem:
            logger.info("Restored %d batch(es) from disk cache", len(self._mem))

    def _persist(self, batch_id: str) -> None:
        record = self._mem.get(batch_id)
        if record is None:
            return
        try:
            payload = json.dumps(self._serialize(record), ensure_ascii=False, indent=2)
            self._batch_path(batch_id).write_text(payload, encoding="utf-8")
        except Exception:
            logger.warning("Failed to persist batch %s to disk", batch_id)

    def _remove_file(self, batch_id: str) -> None:
        try:
            self._batch_path(batch_id).unlink(missing_ok=True)
        except Exception:
            pass

    def get(self, key: str) -> Optional[BatchRecord]:
        return self._mem.get(key)

    def set(self, key: str, record: BatchRecord) -> None:
        self._mem[key] = record
        self._persist(key)

    def persist(self, key: str) -> None:
        """Re-persist after in-place mutation."""
        self._persist(key)


_batches = _DiskBackedBatchCache(BATCH_RECORDS_DIR)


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
    _batches.set(batch_id, record)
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
        _batches.persist(batch_id)
        logger.info("[BATCH] %s status → %s", batch_id, status)


def mark_doc_type_aggregated(batch_id: str, doc_type: str) -> None:
    record = _batches.get(batch_id)
    if record:
        record.aggregated_doc_types.add(doc_type)
        _batches.persist(batch_id)
