import logging

from feature.document_template_parser.graph.DocumentState import DocumentState

logger = logging.getLogger(__name__)

_BASE_CSS = """\
<style>
  .document-page {
    max-width: 210mm;
    margin: 0 auto;
    padding: 20mm;
    font-family: Arial, sans-serif;
    font-size: 12px;
    color: #333;
  }
  .document-page table {
    width: 100%;
    border-collapse: collapse;
    margin-bottom: 1em;
  }
  .document-page th,
  .document-page td {
    border: 1px solid #ccc;
    padding: 6px 8px;
    text-align: left;
  }
  .document-page thead th {
    background-color: #f5f5f5;
    font-weight: bold;
  }
  .document-page .section {
    margin-bottom: 1.5em;
  }
  .signature-grid {
    display: flex;
    flex-direction: column;
    gap: 1.5em;
    margin-top: 2em;
  }
  .sig-row {
    display: flex;
    align-items: flex-end;
    gap: 1em;
  }
  .sig-label {
    font-weight: bold;
    white-space: nowrap;
  }
  .sig-value {
    flex: 1;
    border-bottom: 1px solid #333;
    min-width: 200px;
    min-height: 1.2em;
  }
</style>
"""


def _state_get(state: DocumentState, key: str, default: str = "") -> str:
    if isinstance(state, dict):
        return state.get(key, default)
    return getattr(state, key, default)


def assembler_node(state: DocumentState) -> dict:
    """Concatenate section HTML and wrap with base HTML + CSS."""
    try:
        print("[invoke][node][assembler_node]")
        header_html = _state_get(state, "header_html", "")
        body_html = _state_get(state, "body_html", "")
        footer_html = _state_get(state, "footer_html", "")

        logger.info("[assembler] Combining HTML sections...")

        final_html = (
            "<!DOCTYPE html>\n"
            "<html lang=\"en\">\n"
            "<head>\n"
            "  <meta charset=\"utf-8\">\n"
            "  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">\n"
            f"  {_BASE_CSS}\n"
            "</head>\n"
            "<body>\n"
            "<div class=\"document-page\">\n"
            f"  <div class=\"section header-section\">\n{header_html}\n  </div>\n"
            f"  <div class=\"section body-section\">\n{body_html}\n  </div>\n"
            f"  <div class=\"section footer-section\">\n{footer_html}\n  </div>\n"
            "</div>\n"
            "</body>\n"
            "</html>"
        )

        return {"final_html": final_html}
    except Exception as e:
        print(f"[error][node][assembler_node] {str(e)}")
        raise e
