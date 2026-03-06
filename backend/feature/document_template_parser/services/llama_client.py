"""LlamaCloud parsing service for the document-template-parser pipeline."""

import os
import logging
from pathlib import Path
from typing import Any
from feature.document_template_parser.prompts.image_prompt import _IMAGE_PROMPT_SUPPLEMENT
from shared.constants import LLAMAPARSE_PARSE_MODE

logger = logging.getLogger(__name__)

try:
    from llama_cloud_services import LlamaParse
    LLAMACLOUD_AVAILABLE = True
except ImportError:
    LlamaParse = None
    LLAMACLOUD_AVAILABLE = False

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".tiff"}


def parse_pdf_to_markdown(pdf_path: str) -> str:
    """
    Parse a PDF/image file via LlamaCloud and return raw markdown.

    Raises RuntimeError if the SDK is missing or the API key is unset.
    """
    if not LLAMACLOUD_AVAILABLE:
        raise RuntimeError(
            "LlamaCloud SDK is not installed. Install with: pip install llama-cloud-services"
        )

    api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
    if not api_key:
        raise RuntimeError("LLAMA_CLOUD_API_KEY must be set.")

    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found at {path}")

    parse_mode = LLAMAPARSE_PARSE_MODE
    if LlamaParse is None:
        raise RuntimeError(
            "LlamaCloud SDK is not installed. Install with: pip install llama-cloud-services"
        )
    client = LlamaParse(api_key=api_key, result_type="markdown")

    is_image = path.suffix.lower() in IMAGE_EXTENSIONS
    logger.info(
        "[llama_client] Parsing '%s' with parse_mode=%s (tier=%s)",
        path.name,
        parse_mode,
        parse_mode,
    )
    if is_image:
        logger.info("[llama_client] Image input detected; applying image prompt supplement.")

    parse_kwargs: dict[str, Any] = {}
    if is_image:
        # Many image PDFs benefit from extra guidance; pass as parsing_instruction when supported.
        parse_kwargs["parsing_instruction"] = _IMAGE_PROMPT_SUPPLEMENT

    result = client.parse(str(path), **parse_kwargs)

    md = _coerce_to_markdown(result)
    if not md:
        raise RuntimeError("No markdown content returned from LlamaCloud.")

    logger.info(f"[llama_client] Extracted {len(md)} chars of markdown.")
    return md


def _coerce_to_markdown(result) -> str:
    """Extract markdown text from various LlamaCloud result shapes."""
    # Preferred: llama-cloud-services JobResult helpers
    if hasattr(result, "get_markdown_documents"):
        try:
            docs = result.get_markdown_documents(split_by_page=False)
            if docs:
                return "\n\n".join(getattr(doc, "text", "") for doc in docs if getattr(doc, "text", ""))
        except Exception:
            pass

    if hasattr(result, "markdown") and result.markdown:
        if hasattr(result.markdown, "pages") and result.markdown.pages:
            parts = []
            for page in result.markdown.pages:
                if hasattr(page, "header") and page.header:
                    parts.append(page.header)
                if hasattr(page, "markdown") and page.markdown:
                    parts.append(page.markdown)
                if hasattr(page, "footer") and page.footer:
                    parts.append(page.footer)
            return "\n\n".join(parts)

        if isinstance(result.markdown, str):
            return result.markdown

    if isinstance(result, dict):
        inner = result.get("result") or {}
        return inner.get("markdown") or result.get("markdown") or str(result)

    return str(result)
