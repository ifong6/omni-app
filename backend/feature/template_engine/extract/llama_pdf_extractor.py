import os, re, logging, json, base64, markdown2
from pathlib import Path
from typing import Any, Optional, List, Dict, Tuple
from urllib.request import urlopen, Request
from bs4 import BeautifulSoup
from feature.template_engine.interfaces.base_interfaces import IPDFParser
from feature.template_engine.models.template_models import FormField
from shared.constants import VALID_DOC_TYPES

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
    Integrated with latest SDK (agentic_options), Footer capture, and Logo extraction.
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

        # 1. Get structured markdown/HTML + embedded images from LlamaCloud (single API call)
        md_text, parse_result = self._parse_pdf(pdf_path)

        # 2. Extract company logo from embedded images via GPT-4o-mini classification
        logo_data_uri = self._extract_logo(parse_result)

        # 3. Normalize Chinese-style numbering into proper markdown list syntax
        md_text = self._normalize_markdown(md_text)

        # 4. Convert to HTML with Table, List, and Line-break Support
        html_body = markdown2.markdown(
            md_text,
            extras=[
                "tables",
                "fenced-code-blocks",
                "break-on-newline",   # single newlines → <br> (preserves PDF line structure)
                "cuddled-lists",      # allow lists without a preceding blank line
            ],
        )
        
        # 5. Final structural wrap
        html = f"<!doctype html><html><head><meta charset='utf-8'></head><body>{html_body}</body></html>"

        # 6. Classify the document type from content
        detected_doc_type = self._classify_doc_type(md_text)
        logger.info(f"Detected document type: {detected_doc_type}")

        result = {"layout_html": html, "fields": [], "doc_type": detected_doc_type}
        if logo_data_uri:
            result["logo_data_uri"] = logo_data_uri
        return result

    def _parse_pdf(self, pdf_path: Path) -> Tuple[str, Any]:
        """
        Parse PDF via LlamaCloud in a single API call.
        Returns (markdown_text, raw_parse_result) so callers can access
        both the text content and the embedded image metadata.
        """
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
                "tables": {"output_tables_as_markdown": False}  # Get raw HTML tables for visual fidelity
            },
            "images_to_save": ["embedded"],  # Extract embedded images (logos, icons, etc.)
        }

        with open(pdf_path, "rb") as f:
            # SDK v1.x uses agentic_options.custom_prompt for instructions
            result = client.parsing.parse(
                tier=tier,
                version="latest",
                upload_file=f,
                expand=["markdown", "images_content_metadata"],  # Text + images in one call
                output_options=output_options,
                agentic_options={
                    "custom_prompt": guidance
                }
            )

        md = self._coerce_result_to_markdown(result)
        if not md: raise RuntimeError("No markdown content returned from LlamaCloud.")
        return md, result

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

    # ------------------------------------------------------------------
    # Document type classifier: scans the first ~500 chars of the
    # markdown (where the title / heading lives) for known keywords.
    # Falls back to "quotation" when nothing matches.
    # ------------------------------------------------------------------
    _DOC_TYPE_PATTERNS: Dict[str, List[re.Pattern]] = {
        "invoice": [
            re.compile(r"\b(tax\s+)?invoice\b", re.IGNORECASE),
            re.compile(r"發票|发票", re.IGNORECASE),
        ],
        "purchase": [
            re.compile(r"\bpurchase\s+order\b", re.IGNORECASE),
            re.compile(r"\bP\.?O\.?\b"),                         # PO / P.O.
            re.compile(r"采购订单|採購訂單|采购单|訂購單"),
        ],
        "receipt": [
            re.compile(r"\breceipt\b", re.IGNORECASE),
            re.compile(r"\b(official\s+)?receipt\b", re.IGNORECASE),
            re.compile(r"收据|收據"),
        ],
        "quotation": [
            re.compile(r"\bquot(ation|e)\b", re.IGNORECASE),
            re.compile(r"報價單|報價|报价单|报价"),
        ],
    }

    def _classify_doc_type(self, md_text: str) -> str:
        """
        Determine the document type by scanning the first portion of the
        extracted markdown for known title keywords.

        Checks invoice / purchase / receipt first because they are
        more specific; quotation is checked last as the broadest match.
        Falls back to "quotation" if nothing matches.
        """
        # Only scan the heading area — first ~600 chars is usually enough
        head = md_text[:600]

        # Order matters: check the more specific types before quotation
        priority = ["invoice", "purchase", "receipt", "quotation"]

        for doc_type in priority:
            for pattern in self._DOC_TYPE_PATTERNS[doc_type]:
                if pattern.search(head):
                    return doc_type

        logger.info("No document-type keyword found in heading area — defaulting to quotation.")
        return "quotation"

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

    # ------------------------------------------------------------------
    # Logo extraction: pulls embedded images from the LlamaParse result,
    # classifies each with GPT-4o-mini vision, and returns the first
    # confirmed logo as a base64 data URI ready for <img src="...">.
    # ------------------------------------------------------------------
    def _extract_logo(self, parse_result: Any) -> Optional[str]:
        """
        Extract the company logo from embedded PDF images.
        Returns a full data URI string (e.g. "data:image/png;base64,...") or None.
        """
        candidates = self._get_embedded_images(parse_result)
        if not candidates:
            logger.info("No embedded images found in PDF — skipping logo extraction.")
            return None

        logger.info(f"Found {len(candidates)} embedded image(s), classifying for logo...")

        for img in candidates:
            url = getattr(img, "presigned_url", None)
            if not url:
                continue

            filename = getattr(img, "filename", None) or "unknown"
            is_logo, reason = self._classify_image(url)
            logger.info(f"  Image '{filename}': {'LOGO' if is_logo else 'SKIP'} — {reason}")

            if is_logo:
                data_uri = self._download_as_base64(url)
                if data_uri:
                    logger.info(f"  Logo captured from '{filename}'.")
                    return data_uri

        logger.info("No confirmed logo found among embedded images.")
        return None

    def _get_embedded_images(self, result: Any) -> List[Any]:
        """Extract the image list from the LlamaParse result object."""
        icm = getattr(result, "images_content_metadata", None)
        if not icm:
            return []
        images = getattr(icm, "images", None)
        return list(images) if images else []

    def _classify_image(self, image_url: str) -> Tuple[bool, str]:
        """
        Use GPT-4o-mini vision (via OpenRouter) to classify whether an image
        is a company logo. Sends the presigned URL directly — no download needed.
        Returns (is_logo: bool, reason: str).
        """
        api_key = os.environ.get("OPENROUTER_API_KEY", "")
        if not api_key:
            logger.warning("OPENROUTER_API_KEY not set — skipping logo classification.")
            return False, "OPENROUTER_API_KEY not configured"

        try:
            payload = json.dumps({
                "model": "openai/gpt-4o-mini",
                "messages": [{
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Is this image a company or enterprise logo / brand mark? "
                                "A logo is a graphical symbol, wordmark, or icon that represents "
                                "a company brand — typically found in document headers.\n"
                                "It is NOT: a rubber stamp, a seal, a signature, a table, "
                                "a chart, a decorative border, or a photo.\n\n"
                                "Reply in this exact format:\n"
                                "LOGO: yes or no\n"
                                "REASON: one short sentence"
                            ),
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": image_url, "detail": "low"},
                        },
                    ],
                }],
                "max_tokens": 50,
            }).encode("utf-8")

            req = Request(
                "https://openrouter.ai/api/v1/chat/completions",
                data=payload,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
            )
            with urlopen(req, timeout=30) as resp:
                body = json.loads(resp.read().decode("utf-8"))

            answer = body["choices"][0]["message"]["content"].strip()
            is_logo = "yes" in answer.lower().split("logo:")[-1].split("\n")[0].lower()
            return is_logo, answer

        except Exception as e:
            logger.warning(f"Logo classification request failed: {e}")
            return False, str(e)

    def _download_as_base64(self, url: str) -> Optional[str]:
        """Download image from presigned URL and return as a base64 data URI."""
        try:
            req = Request(url, headers={"User-Agent": "omnigence-template-engine/1.0"})
            with urlopen(req, timeout=30) as resp:
                data = resp.read()
                content_type = resp.headers.get("Content-Type", "image/png")

            # Determine MIME type for the data URI
            if "png" in content_type:
                mime = "image/png"
            elif "jpeg" in content_type or "jpg" in content_type:
                mime = "image/jpeg"
            elif "gif" in content_type:
                mime = "image/gif"
            elif "svg" in content_type:
                mime = "image/svg+xml"
            else:
                mime = "image/png"  # safe fallback

            b64 = base64.b64encode(data).decode("ascii")
            return f"data:{mime};base64,{b64}"

        except Exception as e:
            logger.warning(f"Failed to download logo image: {e}")
            return None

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