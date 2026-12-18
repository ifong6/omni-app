"""Load workspace-discovered job lists from data_local_storage/job_storage/*_pattern.json.

Job types and prefixes themselves are defined in omni-staged.yaml -> job_types.
"""

import json
import logging
from pathlib import Path

from feature.job_registry.models import JobPattern
from shared.constants import JOB_STORAGE_DIR
from util_services.prompt_registry import find_job_type

logger = logging.getLogger(__name__)


def _parse_pattern_file(path: Path) -> JobPattern | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("[job_registry] Skipping unreadable pattern file %s: %s", path.name, exc)
        return None

    prefix = (data.get("detected_prefix") or "").strip()
    if not prefix:
        logger.warning("[job_registry] Skipping %s: missing detected_prefix", path.name)
        return None

    # The job type for a prefix is defined in omni-staged.yaml -> job_types;
    # the file's own job_type field is only used when the prefix isn't listed there.
    jt = find_job_type(prefix)
    job_type = jt.id if jt else (data.get("job_type") or "").strip().upper()
    if not job_type:
        logger.warning(
            "[job_registry] Skipping %s: prefix '%s' is not in omni-staged.yaml job_types",
            path.name,
            prefix,
        )
        return None

    raw_jobs = data.get("jobs", []) or []
    if not isinstance(raw_jobs, list):
        raw_jobs = []

    return JobPattern(
        job_type=job_type,
        detected_prefix=prefix,
        format_pattern=data.get("format_pattern", ""),
        validation_regex=data.get("validation_regex", ""),
        segments=data.get("segments", []) or [],
        jobs=raw_jobs,
        source_file=str(path.name),
    )


def load_all_patterns() -> list[JobPattern]:
    """Discover all registered job-numbering patterns. Returns [] if none exist."""
    if not JOB_STORAGE_DIR.is_dir():
        return []

    patterns: list[JobPattern] = []
    for path in sorted(JOB_STORAGE_DIR.glob("*_pattern.json")):
        parsed = _parse_pattern_file(path)
        if parsed is not None:
            patterns.append(parsed)
    return patterns
