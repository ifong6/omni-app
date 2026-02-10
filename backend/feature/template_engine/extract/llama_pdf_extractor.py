import os, re, logging, markdown2
from pathlib import Path
from typing import Any, Optional, List, Dict
from bs4 import BeautifulSoup
from feature.template_engine.interfaces.base_interfaces import IPDFParser
from feature.template_engine.models.template_models import FormField

logger = logging.getLogger(__name__)

try:
    from llama_cloud import LlamaCloud
    LLAMACLOUD_AVAILABLE = True
except ImportError:
    LlamaCloud = None
    LLAMACLOUD_AVAILABLE = False

class LlamaPDFParser(IPDFParser):
    """
    High-fidelity PDF Parser using LlamaCloud.
    Integrated with latest SDK (agentic_options) and Footer capture logic.
    """
    VALID_TIERS = {"agentic", "agentic_plus", "cost_effective", "fast"}

    def __init__(self):
        self.llamacloud_available = LLAMACLOUD_AVAILABLE

    def analyze_pdf_vision(self, pdf_path: Path, custom_prompt: Optional[str] = None) -> Dict[str, Any]:
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF not found at {pdf_path}")

        if not self.llamacloud_available:
            raise RuntimeError(
                "LlamaCloud SDK is not installed. Install it with: pip install llama-cloud"
            )

        # 1. Get structured markdown/HTML from LlamaCloud
        md_text = self._parse_pdf_to_markdown(pdf_path)

        # 2. Normalize Chinese-style numbering into proper markdown list syntax
        md_text = self._normalize_markdown(md_text)

        # 3. Convert to HTML with Table, List, and Line-break Support
        html_body = markdown2.markdown(
            md_text,
            extras=[
                "tables",
                "fenced-code-blocks",
                "break-on-newline",   # single newlines → <br> (preserves PDF line structure)
                "cuddled-lists",      # allow lists without a preceding blank line
            ],
        )
        
        # 4. Final structural wrap
        html = f"<!doctype html><html><head><meta charset='utf-8'></head><body>{html_body}</body></html>"
        return {"layout_html": html, "fields": [], "doc_type": "quotation"}

    def _parse_pdf_to_markdown(self, pdf_path: Path) -> str:
        api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
        if not api_key: raise RuntimeError("LLAMA_CLOUD_API_KEY must be set.")

        tier = self._resolve_tier()
        client = LlamaCloud(api_key=api_key)

        # UI/UX GUIDANCE: Universal document parsing prompt — works for any
        # quotation, purchase order, invoice, receipt, or similar business doc.
        guidance = """
        Reproduce this document as faithfully as possible. Follow these rules:

        LAYOUT — preserve original positioning:
        1. Render the document title (e.g. 采购订单, 報價單, QUOTATION, INVOICE,
           Purchase Order, etc.) as a top-level markdown heading: # Title
        2. If the PDF has side-by-side blocks (e.g. sender on the left, recipient
           on the right, or order details vs. company info), render them as a
           two-column HTML table WITHOUT borders.  Keep the left/right positions
           exactly as they appear in the original PDF.
        3. Short labeled fields that sit on a single line (e.g. "包装要求:",
           "Payment Terms:", "Validity:") should stay as plain "Label: value"
           text — do NOT wrap them in a table.

        TABLES:
        4. Any tabular data in the PDF (line items, payment terms, pricing grids)
           must be rendered as HTML tables with <thead>/<th> for headers and
           <tbody>/<td> for data rows.

        NUMBERED ITEMS & LISTS:
        5. Numbered notes or clauses (using 1) 2) 3), or 1、2、3、, or a. b. c.,
           or i. ii. iii., etc.) should each be on their own line, output as
           markdown ordered list items: "1. ...", "2. ...".
        6. Sub-items (e.g. 5.1., 5.2., 6.1., a.1, etc.) should be indented
           with four spaces to form nested lists.
        7. Bullet-point lists (•, -, *, ·) should be output as markdown
           unordered list items: "- item".

        SECTION HEADERS:
        8. Bold section titles (备注, 交易条款, Terms & Conditions, Notes,
           Remarks, Payment, Signatures, etc.) should use markdown bold:
           **Section Title:**

        SIGNATURES / APPROVALS:
        9. Signature or approval lines (e.g. 制单人:, Approved by:, Signature:,
           审核:, Client:, 厂商核实:, Authorized by:, etc.) should each be on
           its own line, formatted as "**Label:** value".

        FOOTER:
        10. Capture any small text at the very bottom of the page (page numbers,
            reference codes, legal disclaimers) as footer text.

        GENERAL:
        - Do NOT invent content that is not in the PDF.
        - Preserve the original language (Chinese, English, mixed, etc.).
        - Keep all whitespace, line breaks, and paragraph separations faithful
          to the original document.
        """

        output_options = {
            "markdown": {
                "tables": {"output_tables_as_markdown": False} # Get raw HTML tables for visual fidelity
            }
        }

        with open(pdf_path, "rb") as f:
            # SDK v1.x uses agentic_options.custom_prompt for instructions
            result = client.parsing.parse(
                tier=tier,
                version="latest",
                upload_file=f,
                expand=["markdown"],
                output_options=output_options,
                agentic_options={
                    "custom_prompt": guidance
                }
            )

        md = self._coerce_result_to_markdown(result)
        if not md: raise RuntimeError("No markdown content returned from LlamaCloud.")
        return md

    # ------------------------------------------------------------------
    # Markdown pre-processor: normalizes Chinese-style numbering so that
    # markdown2 can convert them into proper <ol>/<li> elements.
    # ------------------------------------------------------------------
    def _normalize_markdown(self, md: str) -> str:
        """
        Pre-process raw markdown before markdown2 conversion:
        - Convert Chinese-style numbering (1、 2、 or 1） 2）) to markdown ordered lists.
        - Convert sub-numbering (5.1. 5.2.) to indented markdown ordered list items.
        - Ensure blank lines exist around section boundaries so markdown2 doesn't
          merge separate blocks into one paragraph.
        """
        lines = md.split("\n")
        out: list[str] = []

        # Regex patterns
        # Matches lines starting with "1、", "2、", etc. (full-width comma or ideographic comma)
        re_cn_num = re.compile(r"^(\d+)\s*[、，）\)]\s*(.*)$")
        # Matches sub-numbering like "5.1.", "5.1 ", "6.1.", "7.1.1."
        # The \s* allows zero spaces (common in Chinese: "5.1.检验方法")
        re_sub_num = re.compile(r"^(\d+\.\d+\.?)\s*(.+)$")
        # Matches common section headers that should be bold (Chinese + English).
        # Catches: "交易条款：", "备注：", "Terms:", "Notes:", "Remarks:", etc.
        re_section_header = re.compile(
            r"^("
            # Chinese
            r"交易条款|备注|包装要求|品质要求|签署|以下至签名|"
            r"付款条款|付款方式|付款条件|条款及条件|条款与条件|"
            r"特别条款|一般条款|附注|注意事项|说明|温馨提示|"
            r"報價條款|條款及細則|備註|"
            # English (case-insensitive handled by the flag below)
            r"terms\s*(?:&|and)?\s*conditions|notes|remarks|"
            r"payment\s*terms|conditions|special\s*terms|"
            r"general\s*terms|warranty|disclaimer|"
            r"important\s*notice|validity|delivery\s*terms"
            r")\s*[：:]\s*$",
            re.IGNORECASE
        )

        prev_was_list = False

        for line in lines:
            stripped = line.strip()

            # Ensure bold section headers have a blank line before them
            if re_section_header.match(stripped):
                if out and out[-1].strip():
                    out.append("")
                # Wrap in bold if not already
                if not stripped.startswith("**"):
                    out.append(f"**{stripped}**")
                else:
                    out.append(stripped)
                out.append("")  # blank line after header
                prev_was_list = False
                continue

            # Sub-numbering (5.1., 5.2., ...) → indented list item
            m_sub = re_sub_num.match(stripped)
            if m_sub:
                if not prev_was_list and out and out[-1].strip():
                    out.append("")
                out.append(f"    1. {m_sub.group(1)} {m_sub.group(2)}")
                prev_was_list = True
                continue

            # Chinese-style main numbering (1、, 2）, ...) → ordered list
            m_cn = re_cn_num.match(stripped)
            if m_cn:
                if not prev_was_list and out and out[-1].strip():
                    out.append("")
                out.append(f"{m_cn.group(1)}. {m_cn.group(2)}")
                prev_was_list = True
                continue

            # Regular line — if previous line was a list item and this is
            # non-empty non-list content, insert a blank line to close the list.
            if not stripped:
                prev_was_list = False
            elif prev_was_list:
                out.append("")
                prev_was_list = False
            out.append(line)

        return "\n".join(out)

    def _coerce_result_to_markdown(self, result: Any) -> str:
        """Fixes TypeError and captures missing header/body/footer segments."""
        if hasattr(result, "markdown") and result.markdown:
            # Handle the 'Markdown' object which contains page-level data
            if hasattr(result.markdown, "pages") and result.markdown.pages:
                parts = []
                for page in result.markdown.pages:
                    # Captures top metadata/headers
                    if hasattr(page, "header") and page.header:
                        parts.append(f'<div class="doc-header-text">{page.header}</div>')
                    
                    # Captures the main document flow
                    if hasattr(page, "markdown") and page.markdown:
                        parts.append(page.markdown)
                    
                    # Captures the tiny SAP codes and page numbers at the bottom
                    if hasattr(page, "footer") and page.footer:
                        parts.append(f'<div class="doc-footer-text">{page.footer}</div>')
                
                return "\n\n".join(parts)
            
            if isinstance(result.markdown, str):
                return result.markdown

        # Fallback for dictionaries or simplified results
        if isinstance(result, dict):
            inner = result.get("result") or {}
            return inner.get("markdown") or result.get("markdown") or str(result)

        return str(result)

    def _resolve_tier(self) -> str:
        raw = os.environ.get("LLAMAPARSE_MODE", "agentic").strip().lower()
        return raw if raw in self.VALID_TIERS else "agentic"

    def extract_json_only(self, pdf_path: Path, schema: List[Dict]) -> Dict[str, Any]:
        api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
        client = LlamaCloud(api_key=api_key)
        extraction_schema = {f.get("key"): {"type": "string"} for f in schema if f.get("key")}
        with open(pdf_path, "rb") as file:
            result = client.extraction.extract(upload_file=file, schema=extraction_schema)
        return dict(result.data) if hasattr(result, "data") else {}