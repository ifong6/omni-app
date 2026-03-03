import logging
from app.graph.state import DocumentState
from app.services.llm_client import invoke_llm
from app.prompts.templater_prompts import (
    HEADER_SYSTEM_PROMPT,
    BODY_SYSTEM_PROMPT,
    FOOTER_SYSTEM_PROMPT,
)

logger = logging.getLogger(__name__)


def header_templater_node(state: DocumentState) -> dict:
    """Generate blank HTML template for the header section."""
    header_md = state.get("header_md", "")
    doc_type = state.get("doc_type", "unknown")

    logger.info("[templater:header] Generating header HTML...")
    user_content = (
        f"Document type: {doc_type}\n\n"
        f"Header markdown:\n{header_md}"
    )
    header_html = invoke_llm(HEADER_SYSTEM_PROMPT, user_content)
    return {"header_html": header_html}


def body_templater_node(state: DocumentState) -> dict:
    """Generate blank HTML template for the body section."""
    body_md = state.get("body_md", "")

    logger.info("[templater:body] Generating body HTML...")
    body_html = invoke_llm(BODY_SYSTEM_PROMPT, body_md)
    return {"body_html": body_html}


def footer_templater_node(state: DocumentState) -> dict:
    """Generate blank HTML template for the footer section."""
    footer_md = state.get("footer_md", "")

    logger.info("[templater:footer] Generating footer HTML...")
    footer_html = invoke_llm(FOOTER_SYSTEM_PROMPT, footer_md)
    return {"footer_html": footer_html}
