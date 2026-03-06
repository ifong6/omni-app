"""LlamaCloud parsing service for the document-template-parser pipeline."""

import os
import logging
from pathlib import Path
from app.prompts.image_prompt import _IMAGE_PROMPT_SUPPLEMENT

logger = logging.getLogger(__name__)

try:
    from llama_cloud import LlamaCloud

    LLAMACLOUD_AVAILABLE = True
except ImportError:
    LlamaCloud = None
    LLAMACLOUD_AVAILABLE = False

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".tiff"}


def parse_pdf_to_markdown(pdf_path: str) -> str:
    """
    Parse a PDF/image file via LlamaCloud and return raw markdown.

    Raises RuntimeError if the SDK is missing or the API key is unset.
    """
    if not LLAMACLOUD_AVAILABLE:
        raise RuntimeError(
            "LlamaCloud SDK is not installed. Install with: pip install llama-cloud"
        )

    api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
    if not api_key:
        raise RuntimeError("LLAMA_CLOUD_API_KEY must be set.")

    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found at {path}")

    tier = os.getenv("LLAMAPARSE_MODE", "agentic").strip().lower()
    valid_tiers = {"agentic", "agentic_plus", "cost_effective", "fast"}
    if tier not in valid_tiers:
        tier = "agentic"

    client = LlamaCloud(api_key=api_key)

    is_image = path.suffix.lower() in IMAGE_EXTENSIONS
    logger.info(f"[llama_client] Parsing '{path.name}' with tier={tier}")
    if is_image:
        logger.info("[llama_client] Image input detected; applying image prompt supplement.")

    output_options = {
        "markdown": {
            "tables": {"output_tables_as_markdown": False}
        },
    }

    with open(path, "rb") as f:
        parse_kwargs = dict(
            tier=tier,
            version="latest",
            upload_file=f,
            expand=["markdown"],
            output_options=output_options,
        )
        if is_image:
            parse_kwargs["agentic_options"] = {"custom_prompt": _IMAGE_PROMPT_SUPPLEMENT}

        result = client.parsing.parse(**parse_kwargs)

    md = _coerce_to_markdown(result)
    if not md:
        raise RuntimeError("No markdown content returned from LlamaCloud.")

    logger.info(f"[llama_client] Extracted {len(md)} chars of markdown.")
    return md


def _coerce_to_markdown(result) -> str:
    """Extract markdown text from various LlamaCloud result shapes."""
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
