"""Workspace status API controller.

Reads from job_storage/ and template_storage/ to return a consolidated
workspace setup status. Used by the frontend WorkspaceSetupPreview to
hydrate state from disk on mount (survives browser/device changes).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify

from shared.constants import (
    JOB_STORAGE_DIR,
    LEARNED_PROFILE_FILENAME,
    TEMPLATE_STORAGE_DIR,
    VALID_DOC_TYPES,
)

logger = logging.getLogger(__name__)

workspace_bp = Blueprint("workspace", __name__, url_prefix="/api/workspace")


# ── Helpers ──────────────────────────────────────────────────────


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    """Read and parse a JSON file, returning None on any error."""
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("Failed to read %s: %s", path, e)
        return None


def _build_job_registry_status() -> Dict[str, Any]:
    """Scan job_storage/ for pattern files and summarise."""
    result: Dict[str, Any] = {
        "has_pattern": False,
        "patterns": [],
    }

    if not JOB_STORAGE_DIR.is_dir():
        return result

    for pattern_file in sorted(JOB_STORAGE_DIR.glob("*_pattern.json")):
        data = _read_json(pattern_file)
        if data is None:
            continue

        jobs = data.get("jobs", [])
        total_items = sum(
            len(j.get("job_items", [])) for j in jobs
        )

        entry = {
            "prefix": data.get("detected_prefix", ""),
            "format_pattern": data.get("format_pattern", ""),
            "job_count": len(jobs),
            "total_items": total_items,
            "last_sequence": data.get("last_sequence", {}),
            "source_file": data.get("source_file", ""),
            "saved_at": data.get("saved_at", ""),
        }
        result["patterns"].append(entry)

    result["has_pattern"] = len(result["patterns"]) > 0
    return result


def _build_template_status(doc_type: str) -> Dict[str, Any]:
    """Summarise templates + learned profile for one doc_type."""
    storage_dir = TEMPLATE_STORAGE_DIR / doc_type
    entry: Dict[str, Any] = {
        "doc_type": doc_type,
        "templates": [],
        "active_template": None,
        "sample_count": 0,
        "confidence": None,
        "has_learned_profile": False,
        "numbering": None,
        "currency": None,
    }

    if not storage_dir.is_dir():
        return entry

    # List .jsx templates
    jsx_files = sorted(f for f in storage_dir.iterdir() if f.suffix == ".jsx" and f.is_file())
    for jsx in jsx_files:
        schema_path = storage_dir / f"{jsx.stem}_schema.json"
        entry["templates"].append({
            "name": jsx.stem,
            "has_schema": schema_path.is_file(),
            "size": jsx.stat().st_size,
        })

    # Read learned profile
    learned = _read_json(storage_dir / LEARNED_PROFILE_FILENAME)
    if learned:
        entry["has_learned_profile"] = True
        entry["active_template"] = learned.get("active_template")
        entry["sample_count"] = learned.get("sample_count", 0)
        entry["confidence"] = learned.get("confidence")
        entry["numbering"] = learned.get("numbering")
        entry["currency"] = learned.get("currency")

    return entry


# ── Endpoint ─────────────────────────────────────────────────────


@workspace_bp.route("/status", methods=["GET"])
def get_workspace_status():
    """
    Return consolidated workspace setup status from disk.

    Reads:
      - job_storage/*_pattern.json  → job registry status
      - template_storage/{doc_type}/ → template status per doc_type

    Response shape:
    {
      "job_registry": { has_pattern, patterns: [...] },
      "templates": {
        "quotation": { templates, active_template, sample_count, ... },
        "invoice": { ... },
        ...
      }
    }
    """
    job_registry = _build_job_registry_status()

    templates: Dict[str, Any] = {}
    for doc_type in sorted(VALID_DOC_TYPES):
        status = _build_template_status(doc_type)
        # Only include doc_types that have at least one template or a learned profile
        if status["templates"] or status["has_learned_profile"]:
            templates[doc_type] = status

    return jsonify({
        "job_registry": job_registry,
        "templates": templates,
    })
