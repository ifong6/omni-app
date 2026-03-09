"""
Template OneDrive Uploader — upload preview HTML and link to DB record.

Saves a local copy before uploading so OneDrive failures don't lose data.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict

from feature.template_engine.load.repositories.template_repo import _get_default_repo
from shared.constants import DEFAULT_DOC_TYPE
from util_services.onedrive_client import OneDriveClient

logger = logging.getLogger(__name__)

LOCAL_TEMPLATE_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "templates"


def _local_path(template_id: str, doc_type: str) -> Path:
    d = LOCAL_TEMPLATE_DIR / doc_type
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{template_id}.html"


def save_local(template_id: str, preview_html: str, doc_type: str = DEFAULT_DOC_TYPE) -> Path:
    """Persist preview HTML to local disk. Returns the file path."""
    p = _local_path(template_id, doc_type)
    p.write_text(preview_html, encoding="utf-8")
    logger.info("Saved local backup: %s", p)
    return p


def upload_to_onedrive(
    user_id: str,
    template_id: str,
    preview_html: str,
    doc_type: str = DEFAULT_DOC_TYPE,
) -> str:
    """Upload preview HTML to OneDrive. Returns the OneDrive path."""
    onedrive = OneDriveClient()
    onedrive_path = f"templates/{doc_type}/{template_id}.html"
    onedrive.upload_for_user(
        user_id=user_id,
        file_path=f"/{onedrive_path}",
        content=preview_html.encode("utf-8"),
        content_type="text/html; charset=utf-8",
    )
    logger.info("Uploaded template %s to OneDrive: %s", template_id, onedrive_path)
    return onedrive_path


def upload_and_link(
    user_id: str,
    template_id: str,
    preview_html: str,
    doc_type: str = DEFAULT_DOC_TYPE,
) -> Dict[str, Any]:
    """Save locally, upload to OneDrive, update DB record."""
    save_local(template_id, preview_html, doc_type)
    onedrive_path = upload_to_onedrive(user_id, template_id, preview_html, doc_type)

    repo = _get_default_repo()
    repo.update(template_id, layout_html_path=onedrive_path)
    template = repo.fetch_template(template_id)

    return {
        "success": True,
        "template": template,
        "template_id": template_id,
        "onedrive_path": onedrive_path,
    }


def retry_upload(template_id: str, user_id: str, doc_type: str = DEFAULT_DOC_TYPE) -> Dict[str, Any]:
    """Retry OneDrive upload from the local backup file."""
    p = _local_path(template_id, doc_type)
    if not p.exists():
        raise FileNotFoundError(
            f"No local backup for template {template_id} at {p}. "
            "Pipeline must be re-run."
        )
    preview_html = p.read_text(encoding="utf-8")
    return upload_and_link(user_id, template_id, preview_html, doc_type)
