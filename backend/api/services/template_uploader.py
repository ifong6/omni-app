"""
Template Local Storage — save JSX to local disk.

OneDrive uploads are currently paused; files are stored under template_storage/.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict

from shared.constants import DEFAULT_DOC_TYPE

logger = logging.getLogger(__name__)

TEMPLATE_STORAGE_DIR = Path(__file__).resolve().parent.parent.parent.parent / "template_storage"


def _local_dir(doc_type: str) -> Path:
    d = TEMPLATE_STORAGE_DIR / doc_type
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_local_jsx(original_name: str, jsx_code: str, doc_type: str = DEFAULT_DOC_TYPE) -> Path:
    """Persist template JSX to local disk using the original uploaded name."""
    stem = Path(original_name).stem
    p = _local_dir(doc_type) / f"{stem}.jsx"
    p.write_text(jsx_code, encoding="utf-8")
    logger.info("Saved local JSX: %s (%d bytes)", p, p.stat().st_size)
    return p


def save_and_link(
    template_id: str,
    jsx_code: str,
    original_name: str,
    doc_type: str = DEFAULT_DOC_TYPE,
) -> Dict[str, Any]:
    """Save JSX locally. DB linking skipped for now."""
    jsx_path = save_local_jsx(original_name, jsx_code, doc_type)

    return {
        "success": True,
        "template_id": template_id,
        "jsx_path": str(jsx_path),
    }
