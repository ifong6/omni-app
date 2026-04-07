"""
Per-file structured logging for batch upload pipeline runs.

Uses contextvars so each thread automatically gets batch/job context
injected into every log record without passing arguments around.
"""
from __future__ import annotations

import contextvars
import logging
from typing import Optional

# Context variables — set per-thread (or per-asyncio-task)
batch_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "batch_id", default=None,
)
job_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "job_id", default=None,
)
file_index_var: contextvars.ContextVar[Optional[int]] = contextvars.ContextVar(
    "file_index", default=None,
)
filename_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "filename", default=None,
)


class BatchContextFilter(logging.Filter):
    """Injects batch_id, job_id, file_index, filename into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.batch_id = batch_id_var.get(None) or "-"  # type: ignore[attr-defined]
        record.job_id = job_id_var.get(None) or "-"  # type: ignore[attr-defined]
        record.file_index = file_index_var.get(None)  # type: ignore[attr-defined]
        record.filename = filename_var.get(None) or "-"  # type: ignore[attr-defined]
        return True


def get_batch_logger(name: str) -> logging.Logger:
    """Create a logger with the batch context filter pre-attached."""
    logger = logging.getLogger(name)
    if not any(isinstance(f, BatchContextFilter) for f in logger.filters):
        logger.addFilter(BatchContextFilter())
    return logger


BATCH_LOG_FORMAT = (
    "%(asctime)s [%(levelname)s] "
    "[batch=%(batch_id)s job=%(job_id)s file=%(file_index)s] "
    "%(name)s: %(message)s"
)
