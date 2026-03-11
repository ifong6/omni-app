from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from feature.document_template_parser.pipeline import run_full
from shared.constants import DEFAULT_DOC_TYPE

logger = logging.getLogger(__name__)

def extract_template_v3(
    pdf_path: Path,
    user_id: str,
    doc_type: str = DEFAULT_DOC_TYPE,
    template_name: Optional[str] = None,
    original_name: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    """
    Create template using the V3 pipeline (pipeline.py).
    JSX is persisted to template_storage/ by the pipeline itself (last step).
    """
    try:
        if not pdf_path.exists():
            raise FileNotFoundError(str(pdf_path))

        with tempfile.TemporaryDirectory(prefix="template_v3_") as tmp_dir:
            output_dir = Path(tmp_dir)
            results = asyncio.run(run_full(pdf_path, output_dir))

            if not results or not results.get("steps"):
                return {"error": "V3 pipeline produced no results."}, 500

            classified_doc_type = results.get("doc_type", doc_type)
            jsx_storage_path = results.get("jsx_storage_path")

        if not jsx_storage_path:
            return {"error": "V3 pipeline did not produce stored JSX."}, 500

        return {
            "success": True,
            "jsx_path": jsx_storage_path,
            "doc_type": classified_doc_type,
        }, 201

    except FileNotFoundError:
        return {"error": f"PDF file not found: {pdf_path}"}, 404
    except Exception as exc:
        logger.exception("Template creation via V3 pipeline failed.")
        return {"error": f"An unexpected error occurred: {exc}"}, 500
