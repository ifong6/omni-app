import logging
import os
from llama_cloud import LlamaCloud

from feature.document_template_parser.graph.DocumentState import DocumentState

logger = logging.getLogger(__name__)

LLAMA_CLOUD_API_KEY: str = os.environ.get("LLAMA_CLOUD_API_KEY", "")
if not LLAMA_CLOUD_API_KEY:
    raise ValueError("LLAMA_CLOUD_API_KEY is not set")


async def extractor_node(state: DocumentState) -> dict:
    try:
        pdf_path = state.get("raw_pdf_path") if isinstance(state, dict) else getattr(state, "raw_pdf_path", None)

        if not pdf_path:
            raise ValueError("raw_pdf_path is missing from state")

        logger.info("[extractor] Processing: %s", pdf_path)

        client = LlamaCloud(api_key=LLAMA_CLOUD_API_KEY)

        with open(str(pdf_path), "rb") as f:
            result = client.parsing.parse(
                upload_file=f,
                tier="agentic_plus",
                version="2025-11-18",
                expand=["markdown_full"],
            )

        raw_markdown: str = result.markdown_full or ""

        if not raw_markdown.strip():
            raise ValueError("LlamaParse returned empty content")

        return {"raw_markdown": raw_markdown}

    except Exception as e:
        logger.error("[extractor] Failed: %s", e)
        raise