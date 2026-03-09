from __future__ import annotations

import asyncio
import json
import logging
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from feature.document_template_parser.pipeline import run_full
from feature.template_engine.load.repositories.template_repo import _get_default_repo
from feature.template_engine.models.template_models import FormField
from shared.constants import DEFAULT_DOC_TYPE
from shared.supabase_storage import upload_template_html

logger = logging.getLogger(__name__)

TYPE_MAP = {
    "number": "number",
    "integer": "number",
    "boolean": "text",
    "array": "text",
    "object": "text",
    "string": "text",
}


def _props_schema_to_fields(props_schema: dict) -> list[FormField]:
    """Convert V3 props_schema properties into FormField objects for DB storage."""
    fields: list[FormField] = []
    for key, info in props_schema.get("properties", {}).items():
        prop_type = info.get("type", "string")
        fields.append(FormField(
            label=info.get("title", key),
            value=str(info.get("default", "")),
            key=key,
            field_type=TYPE_MAP.get(prop_type, "text"),
        ))
    return fields


def extract_template_v3(
    pdf_path: Path,
    user_id: str,
    doc_type: str = DEFAULT_DOC_TYPE,
    template_name: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    """
    Create template using the V3 pipeline (pipeline.py).
    """
    try:
        if not pdf_path.exists():
            raise FileNotFoundError(str(pdf_path))

        with tempfile.TemporaryDirectory(prefix="template_v3_") as tmp_dir:
            output_dir = Path(tmp_dir)
            results = asyncio.run(run_full(pdf_path, output_dir))

            if not results or not results.get("steps"):
                return {"error": "V3 pipeline produced no results."}, 500

            final_dir = output_dir / "8_final_output"
            template_jsx_path = final_dir / "template.jsx"
            props_schema_path = final_dir / "props_schema.json"
            preview_html_path = final_dir / "template_preview.html"

            if not template_jsx_path.exists():
                return {"error": "V3 pipeline did not produce template.jsx."}, 500

            props_schema = json.loads(props_schema_path.read_text(encoding="utf-8")) if props_schema_path.exists() else {}
            preview_html = preview_html_path.read_text(encoding="utf-8") if preview_html_path.exists() else ""

        if not preview_html:
            return {"error": "V3 pipeline did not produce HTML preview."}, 500

        fields = _props_schema_to_fields(props_schema)

        repo = _get_default_repo()
        template_id = repo.save_template_definition(
            user_id=user_id,
            html="",
            fields=fields,
            name=template_name,
            doc_type=doc_type,
            layout_html_path=None,
        )

        object_path = upload_template_html(
            user_id=user_id,
            template_id=template_id,
            html=preview_html,
        )
        repo.update(template_id, layout_html_path=object_path)

        template = repo.fetch_template(template_id)

        return {
            "success": True,
            "template": template,
            "template_id": template_id,
            "object_path": object_path,
        }, 201

    except FileNotFoundError:
        return {"error": f"PDF file not found: {pdf_path}"}, 404
    except Exception as exc:
        logger.exception("Template creation via V3 pipeline failed.")
        return {"error": f"An unexpected error occurred: {exc}"}, 500
