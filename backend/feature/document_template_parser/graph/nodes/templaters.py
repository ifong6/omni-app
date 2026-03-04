import logging
from feature.document_template_parser.graph.DocumentState import DocumentState
from feature.document_template_parser.services.llm_client import invoke_llm
from feature.document_template_parser.prompts.header_prompt import HEADER_SYSTEM_PROMPT, HeaderTemplateOutput
from feature.document_template_parser.prompts.body_prompt import BODY_TEMPLATE_PROMPT, BodyTemplateOutput
from feature.document_template_parser.prompts.footer_prompt import FOOTER_SYSTEM_PROMPT, FooterTemplateOutput

logger = logging.getLogger(__name__)


def _state_get(state: DocumentState, key: str, default: str = "") -> str:
    if isinstance(state, dict):
        return state.get(key, default)
    return getattr(state, key, default)


def header_templater_node(state: DocumentState) -> dict:
    """Generate blank HTML template for the header section."""
    try:
        print("[invoke][node][header_templater_node]")
        header_md = _state_get(state, "header_md", "")
        doc_type = _state_get(state, "doc_type", "unknown")

        logger.info("[templater:header] Generating header HTML...")
        prompt = HEADER_SYSTEM_PROMPT.format(doc_type=doc_type, chunk_text=header_md)
        response = invoke_llm(prompt, HeaderTemplateOutput)
        return {"header_html": response.header_html}
    except Exception as e:
        print(f"[error][node][header_templater_node] {str(e)}")
        raise e


def body_templater_node(state: DocumentState) -> dict:
    """Generate blank HTML template for the body section."""
    try:
        print("[invoke][node][body_templater_node]")
        body_md = _state_get(state, "body_md", "")
        doc_type = _state_get(state, "doc_type", "unknown")

        logger.info("[templater:body] Generating body HTML...")
        prompt = BODY_TEMPLATE_PROMPT.format(doc_type=doc_type, chunk_text=body_md)
        response = invoke_llm(prompt, BodyTemplateOutput)
        return {"body_html": response.body_html}
    except Exception as e:
        print(f"[error][node][body_templater_node] {str(e)}")
        raise e


def footer_templater_node(state: DocumentState) -> dict:
    """Generate blank HTML template for the footer section."""
    try:
        print("[invoke][node][footer_templater_node]")
        footer_md = _state_get(state, "footer_md", "")
        doc_type = _state_get(state, "doc_type", "unknown")

        logger.info("[templater:footer] Generating footer HTML...")
        prompt = FOOTER_SYSTEM_PROMPT.format(doc_type=doc_type, chunk_text=footer_md)
        response = invoke_llm(prompt, FooterTemplateOutput)
        return {"footer_html": response.footer_html}
    except Exception as e:
        print(f"[error][node][footer_templater_node] {str(e)}")
        raise e
