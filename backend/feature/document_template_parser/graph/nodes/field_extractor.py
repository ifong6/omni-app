import logging

from feature.document_template_parser.graph.DocumentState import DocumentState
from feature.template_engine.transform.html_postprocess import HTMLPostprocessor

logger = logging.getLogger(__name__)


def _state_get(state: DocumentState, key: str, default=None):
    if isinstance(state, dict):
        return state.get(key, default)
    return getattr(state, key, default)


def field_extractor_node(state: DocumentState) -> dict:
    """Extract form fields from validated HTML."""
    try:
        print("[invoke][node][field_extractor_node]")
        final_html = _state_get(state, "final_html", "")

        if not final_html:
            logger.warning("[field_extractor] No final_html; returning empty raw_fields.")
            return {"raw_fields": []}

        raw_fields = HTMLPostprocessor().extract_fields_from_html(final_html)
        logger.info("[field_extractor] Extracted %s field(s).", len(raw_fields))
        return {"raw_fields": raw_fields}
    except Exception as e:
        print(f"[error][node][field_extractor_node] {str(e)}")
        raise e
