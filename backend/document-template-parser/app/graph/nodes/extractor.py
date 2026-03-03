import logging
from app.graph.state import DocumentState
from app.services.llama_client import parse_pdf_to_markdown

logger = logging.getLogger(__name__)


def extractor_node(state: DocumentState) -> dict:
    """Call LlamaCloud to parse the raw PDF into markdown."""
    pdf_path = state.get("raw_pdf_path", "")
    logger.info(f"[extractor] Processing PDF: {pdf_path}")

    raw_markdown = parse_pdf_to_markdown(pdf_path)
    return {"raw_markdown": raw_markdown}
