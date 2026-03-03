import logging
from app.graph.DocumentState import DocumentState
from app.services.llama_client import parse_pdf_to_markdown

logger = logging.getLogger(__name__)


def extractor_node(state: DocumentState) -> dict:
    """Extract markdown from state['raw_pdf_path'] via LlamaCloud."""
    pdf_path = (
        state.get("raw_pdf_path", "")
        if isinstance(state, dict)
        else getattr(state, "raw_pdf_path", "")
    )
    if not pdf_path:
        raise ValueError("raw_pdf_path is required for extractor_node")

    logger.info("[extractor] Processing PDF: %s", pdf_path)
    raw_markdown = parse_pdf_to_markdown(str(pdf_path))
    return {"raw_markdown": raw_markdown}
