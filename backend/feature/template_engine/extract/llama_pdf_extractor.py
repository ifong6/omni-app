import os, re, logging, json, base64, markdown2
from pathlib import Path
from typing import Any, Optional, List, Dict, Tuple
from urllib.request import urlopen, Request
from bs4 import BeautifulSoup
from feature.template_engine.interfaces.base_interfaces import IPDFParser
from feature.template_engine.models.template_models import FormField
from shared.constants import (
    VALID_DOC_TYPES,
    DEFAULT_DOC_TYPE,
    DOC_TYPE_PRIORITY,
    DOC_TYPE_SCAN_CHARS,
    LOGO_CLASSIFY_MAX_TOKENS,
    LOGO_CLASSIFY_MODEL,
    OPENROUTER_API_URL,
    API_TIMEOUT_SECONDS,
    USER_AGENT,
    LLAMAPARSE_DEFAULT_TIER,
    LLAMAPARSE_VALID_TIERS,
)

logger = logging.getLogger(__name__)

# File extensions treated as camera photos / scans (not native digital PDFs).
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"}

try:
    from llama_cloud.client import LlamaCloud
    LLAMACLOUD_AVAILABLE = True
except ImportError:
    LlamaCloud = None
    LLAMACLOUD_AVAILABLE = False

class LlamaPDFParser(IPDFParser):
    """
    High-fidelity PDF Parser using LlamaCloud.
    Integrated with latest SDK (agentic_options), Footer capture, and Logo extraction.
    """

    # ------------------------------------------------------------------
    # Doc-type-specific prompt fragments.
    # Each type gets a tailored DOCUMENT-SPECIFIC section appended to the
    # shared base prompt so the parser pays attention to the sections and
    # layout conventions unique to that document type.
    # ------------------------------------------------------------------
    _BASE_PROMPT = """
        Reproduce this document as faithfully as possible. Follow these rules:

        LAYOUT — preserve original positioning:
        1. Render the document title as an HTML heading tag: <h1>Title</h1>
           Do NOT use markdown "#" syntax for headings — always use <h1> tags
           so that no literal "#" characters appear in the output.
        2. CENTERED CONTENT: If any text in the PDF is visually centered
           (e.g. company name, document title, totals row, or section headings),
           wrap it with <div style="text-align:center">...</div> or use
           <p style="text-align:center"> to preserve the centering. This is
           common for titles, company headers, and summary lines. Do NOT left-
           align content that is centered in the original document.
        3. CRITICAL — TWO-COLUMN / SIDE-BY-SIDE CONTENT:
           Scan the ENTIRE page for any content that appears in parallel columns
           (left block next to a right block). This is extremely common in business
           documents and may occur MULTIPLE TIMES on a single page. Examples:
           - Company info on the left, document metadata on the right
           - Buyer/sender details on the left, supplier/recipient on the right
           - Delivery address on the left, billing address on the right
           - Any two labeled sections that sit at the same vertical position
           For EACH pair of side-by-side blocks, render them as a two-column HTML
           table WITHOUT borders, using <td style="vertical-align:top"> for each
           column. Each column's internal content (multiple lines, labeled fields)
           should be preserved inside its <td> cell. Do NOT flatten side-by-side
           blocks into a single column — this destroys the document layout.
        4. Short labeled fields that sit on a single line (e.g. "Payment Terms:",
           "Validity:") should stay as plain "Label: value" text — do NOT wrap
           them in a table unless they are part of a side-by-side pair.

        TABLES:
        5. Any tabular data (line items, pricing grids, payment schedules) must be
           rendered as HTML tables with <thead>/<th> for headers and <tbody>/<td>
           for data rows. Preserve every column — do not merge or drop columns.

        NUMBERED ITEMS & LISTS:
        6. Numbered notes or clauses (1) 2) 3), 1、2、3、, a. b. c., i. ii. iii.)
           should each be on their own line as markdown ordered list items.
        7. Sub-items (5.1., 5.2., 6.1.) should be indented with four spaces to
           form nested lists.
        8. Bullet-point lists (•, -, *, ·) → markdown unordered list items.

        SECTION HEADERS:
        9. Bold section titles should use markdown bold: **Section Title:**

        SIGNATURES / APPROVALS:
        10. Signature or approval lines should each be on their own line,
            formatted as "**Label:** value".

        FOOTER:
        11. Capture any small text at the very bottom of the page (page numbers,
            reference codes, legal disclaimers) as footer text.

        GENERAL:
        - Do NOT invent content that is not in the PDF.
        - Preserve the original language (Chinese, English, mixed, etc.).
        - Keep all whitespace, line breaks, and paragraph separations faithful
          to the original document.
    """

    _DOC_TYPE_PROMPTS: Dict[str, str] = {
        "quotation": """
        DOCUMENT-SPECIFIC GUIDANCE — QUOTATION (報價單 / 报价单):
        This is a quotation — a formal price offer from a company to a client/customer.
        Documents may be in English, Chinese (Traditional or Simplified), or mixed.

        TYPICAL LAYOUT (top to bottom):
        1. HEADER — Title (報價單 / QUOTATION / Quote) + document metadata.
           Often a two-column layout:
           Left: company logo, company name (公司名稱), address (地址),
                 phone (電話), fax (傳真), email.
           Right: quotation number (報價編號), date (日期),
                  validity/expiry (有效期), reference number (參考編號).
           → Render as a borderless two-column HTML table if side-by-side.
        2. CLIENT / RECIPIENT — "To:" / "致:", "Attn:" / "聯繫人:",
           client name (客戶名稱), address, contact person.
           May sit beside the header details or below them — preserve position.
        3. PROJECT / SUBJECT — Project name (工程名稱 / 項目名稱), site address
           (工地地址), scope description (工程範圍).
        4. LINE ITEMS TABLE — The core pricing table. Common columns:
           Item # (項次/編號), description (說明/描述), quantity (數量),
           unit (單位), unit price (單價), subtotal (小計).
           Preserve every column exactly as shown. Do not merge or omit any.
        5. TOTALS — Subtotal (小計), discount (折扣), tax/VAT (稅),
           grand total (總計 / 合計). Usually right-aligned below the line items.
        6. TERMS & CONDITIONS (條款及細則 / 交易条款) — Payment terms (付款條件),
           delivery terms (交貨條件), warranty (保養), validity period (有效期限),
           special conditions. Often numbered clauses.
        7. REMARKS / NOTES (備註 / 备注) — Exclusions, clarifications, notes.
        8. SIGNATURES (簽署) — Prepared by (制單人 / 編制), approved by (批准 / 審核),
           client acceptance (客戶確認). Each on its own line as **Label:** value.
        """,

        "invoice": """
        DOCUMENT-SPECIFIC GUIDANCE — INVOICE (發票 / 发票):
        This is an invoice — a billing document requesting payment for goods or services.
        Documents may be in English, Chinese (Traditional or Simplified), or mixed.

        TYPICAL LAYOUT (top to bottom):
        1. HEADER — Title (發票 / INVOICE / TAX INVOICE / 增值稅發票) + company identity.
           Often a two-column layout:
           Left: company logo, company name (公司名稱), registration/tax ID
                 (統一編號 / 稅號), address (地址).
           Right: invoice number (發票號碼), invoice date (發票日期), due date.
           → Render as a borderless two-column HTML table if side-by-side.
        2. BILLING / SHIPPING — Very commonly two-column:
           Left: "From" / company billing details (開票方).
           Right: "Bill To" (帳單寄送 / 購買方) and/or "Ship To" (送貨地址)
                  customer details.
           → Must be a two-column table — do NOT stack into one column.
        3. INVOICE DETAILS — Invoice number (發票號碼), invoice date (開票日期),
           due date (到期日 / 付款期限), payment terms (付款條件, e.g. Net 30),
           purchase order reference (訂單號), account number (帳號).
        4. LINE ITEMS TABLE — Description (品名/說明), quantity (數量),
           unit price (單價), amount (金額).
           May include a tax column per line. Preserve all columns exactly.
        5. TAX / TOTALS — Subtotal (小計), tax/VAT (稅額, with rate),
           discounts (折扣), credits, total amount due (應付總額 / 合計).
           Preserve the calculation structure and alignment.
        6. PAYMENT INSTRUCTIONS (付款方式) — Bank name (銀行名稱),
           account number (帳號), SWIFT/BIC, accepted payment methods.
           Capture every detail precisely.
        7. NOTES (備註) — Late payment penalties, early payment discounts, messages.
        8. FOOTER — Company registration info, legal disclaimers.
        """,

        "purchase": """
        DOCUMENT-SPECIFIC GUIDANCE — PURCHASE ORDER (采购订单 / 採購訂單 / 訂購單):
        This is a purchase order (PO) — a buyer's formal order sent to a supplier/vendor.
        Documents may be in English, Chinese (Traditional or Simplified), or mixed.

        IMPORTANT: Purchase orders typically have MULTIPLE side-by-side sections
        stacked vertically. You must detect and preserve ALL of them as separate
        two-column HTML tables (borderless). Do not flatten any of them.

        TYPICAL LAYOUT (top to bottom):
        1. HEADER — Title (采购订单 / PURCHASE ORDER / 訂購單) + order metadata.
           Often a two-column layout:
           Left: company logo, document title.
           Right: PO/order number (订单号 / 採購單號), order date (订单时间),
                  delivery date (交货日期 / 交貨日期).
           → Render as a borderless two-column HTML table if side-by-side.
        2. BUYER / SUPPLIER — Almost always two-column:
           Left: buyer/purchaser (采购方 / 買方) — company name, address (地址),
                 contact person (联系人 / 聯繫人), phone (电话), fax (传真), email.
           Right: supplier/vendor (供应商 / 供應商) — company name, address,
                  contact person, phone, fax, email.
           → MUST be rendered as a two-column HTML table. This is critical.
        3. DELIVERY ADDRESS (交货地址 / 送貨地址) — May sit beside another block
           (e.g. billing address) or stand alone. If side-by-side, use two-column table.
           Includes: address, contact at site (联系人), receiving hours.
        4. ORDER DETAILS — PO number, date, expected delivery date (交货日期),
           shipping method (运输方式), shipping terms (FOB, CIF, etc.),
           payment terms (付款条件 / 付款方式), supplier reference (供应商报价单号).
        5. LINE ITEMS TABLE — The core order table. Common columns:
           Item # (序号/项次), part/product code (物料编码), description (品名/描述),
           quantity (数量), unit (单位), unit price (单价), line total (金额).
           May include a specifications or remarks column. Preserve every column.
        6. TOTALS — Subtotal (小计), shipping/freight (运费), tax (税额),
           grand total (合计 / 总计).
        7. PACKAGING / QUALITY (包装要求 / 品质要求) — Packaging requirements,
           quality standards, inspection notes (检验要求). Keep as labeled text fields.
        8. TERMS & CONDITIONS (条款及条件 / 交易条款) — Acceptance terms, cancellation,
           warranty (保修), quality standards, penalty clauses. Often numbered.
        9. APPROVAL SIGNATURES — Requested by (制单人), approved by (批准 / 审核),
           authorized by (授权). Supplier acknowledgement (厂商核实 / 供应商确认).
           Each on its own line as **Label:** value.
        """,

        "receipt": """
        DOCUMENT-SPECIFIC GUIDANCE — RECEIPT (收據 / 收据):
        This is a receipt — proof of payment for a completed transaction.
        Documents may be in English, Chinese (Traditional or Simplified), or mixed.

        TYPICAL LAYOUT (top to bottom):
        1. HEADER — Company/store identity + receipt title. May be two-column:
           Left: logo, company name (公司名稱), branch address (分店地址), phone (電話).
           Right: "RECEIPT" / "OFFICIAL RECEIPT" (收據 / 正式收據) title,
                  receipt number (收據編號), date/time (日期/時間).
           → Render as a borderless two-column HTML table if side-by-side.
        2. PAYER / CUSTOMER — "Received from" (茲收到) + customer name (客戶名稱),
           customer ID, account number. May be minimal (single line) or a small block.
        3. ITEMS / SERVICES — What was paid for (收費項目). May be a simple line
           item table or just a text description with amounts. Preserve the format.
        4. PAYMENT DETAILS (付款詳情) — Amount paid (已付金額),
           payment method (付款方式: cash/現金, card/信用卡, cheque/支票, transfer/轉賬),
           reference numbers (cheque #, card last 4 digits, transaction ID).
        5. TOTALS — Subtotal (小計), tax (稅), total (總計), amount tendered (實收),
           change given (找零/找回). For official receipts: total in words
           (大寫金額, e.g. "澳門幣壹仟圓正").
        6. ACKNOWLEDGEMENT — "Payment received with thanks" (款項收訖),
           authorized signature (簽署 / 經手人), company stamp/seal area (公司蓋章).
        7. FOOTER — Registration info, receipt validity notice, refund policy (退款政策).
        """,
    }

    # ------------------------------------------------------------------
    # Image-specific prompt supplement.
    # Appended when the uploaded file is a photo/scan rather than a
    # native digital PDF.  Photos lack a text layer so the parser
    # tends to linearise content — these rules counteract that.
    # ------------------------------------------------------------------
    _IMAGE_PROMPT_SUPPLEMENT = """
        IMPORTANT — THIS INPUT IS A PHOTOGRAPH OR SCAN, NOT A NATIVE DIGITAL PDF.
        Camera photos and scans lack embedded text layers and structural tags,
        so the visual spatial layout is the ONLY source of truth.  Follow these
        extra rules to avoid common photo-extraction mistakes:

        1. ONE VISUAL LINE = ONE OUTPUT LINE.
           Every piece of text that occupies its own visual line in the photo
           must appear on its own line in your output.  Do NOT concatenate
           adjacent lines into a single line or paragraph.  This is the most
           critical rule for photos.

        2. HEADER / LETTERHEAD BLOCKS:
           When multiple lines of text are stacked and visually centered at the
           top of the page (company name, address, phone, etc.), output them as
           a centered multi-line block with <br> between lines.  Do NOT merge
           them into one run-on line.

        3. DOCUMENT TITLE vs. REFERENCE NUMBER:
           The document title and any reference/serial number near it are
           separate pieces of information.  Keep them on distinct lines or in
           a side-by-side layout — do NOT fold the number into the header
           address block.

        4. LABELED FORM FIELDS:
           Any "Label: value" pair that sits on its own printed line in the
           photo (regardless of language) must stay on its own line in the
           output as **Label:** value.  Do NOT combine multiple label-value
           pairs onto one line.

        5. HANDWRITTEN OR STAMPED TEXT:
           Transcribe handwritten and stamped entries as accurately as possible.
           Place the transcription in the same structural position (table cell,
           field value, etc.) as the handwriting appears in the photo.  If text
           is partially illegible, provide your best interpretation.

        6. PRE-PRINTED FORM STRUCTURES:
           If the photo contains pre-printed grids, checkboxes, column headers,
           or ruled sections, reproduce them as HTML table rows and columns
           preserving every column — even if some cells are empty.

        7. SPATIAL GROUPING:
           Text blocks that appear side-by-side in the photo must be rendered
           as side-by-side columns (borderless HTML table), not stacked
           vertically.  Text blocks stacked vertically must stay stacked —
           do NOT rearrange the reading order.
    """

    VALID_TIERS = LLAMAPARSE_VALID_TIERS

    def __init__(self):
        self.llamacloud_available = LLAMACLOUD_AVAILABLE

    def _build_prompt(self, doc_type: str, *, is_image: bool = False) -> str:
        """Build the full extraction prompt by combining the shared base with
        doc-type-specific guidance. Falls back to DEFAULT_DOC_TYPE if unknown.
        When *is_image* is True, appends extra rules for photo/scan inputs."""
        specific = self._DOC_TYPE_PROMPTS.get(doc_type, self._DOC_TYPE_PROMPTS[DEFAULT_DOC_TYPE])
        prompt = self._BASE_PROMPT + "\n" + specific
        if is_image:
            prompt += "\n" + self._IMAGE_PROMPT_SUPPLEMENT
        return prompt

    def analyze_pdf_vision(self, pdf_path: Path, custom_prompt: Optional[str] = None, doc_type: str = DEFAULT_DOC_TYPE) -> Dict[str, Any]:
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF not found at {pdf_path}")

        if not self.llamacloud_available:
            raise RuntimeError(
                "LlamaCloud SDK is not installed. Install it with: pip install llama-cloud"
            )

        # 1. Get structured markdown/HTML + embedded images from LlamaCloud (single API call)
        md_text, parse_result = self._parse_pdf(pdf_path, doc_type=doc_type)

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
        logger.info(f"Detected document type: {detected_doc_type} (prompt was for: {doc_type})")

        result = {"layout_html": html, "fields": [], "doc_type": detected_doc_type}
        if logo_data_uri:
            result["logo_data_uri"] = logo_data_uri
        return result

    def _parse_pdf(self, pdf_path: Path, doc_type: str = DEFAULT_DOC_TYPE) -> Tuple[str, Any]:
        """
        Parse PDF via LlamaCloud in a single API call.
        Returns (markdown_text, raw_parse_result) so callers can access
        both the text content and the embedded image metadata.
        Uses doc_type to select a tailored extraction prompt.
        """
        api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
        if not api_key: raise RuntimeError("LLAMA_CLOUD_API_KEY must be set.")

        tier = self._resolve_tier()
        client = LlamaCloud(api_key=api_key)

        is_image = pdf_path.suffix.lower() in IMAGE_EXTENSIONS
        guidance = self._build_prompt(doc_type, is_image=is_image)
        if is_image:
            logger.info(f"Image file detected ({pdf_path.suffix}), using image-specific prompt supplement")
        logger.info(f"Using {doc_type}-specific extraction prompt")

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
        Falls back to DEFAULT_DOC_TYPE if nothing matches.
        """
        head = md_text[:DOC_TYPE_SCAN_CHARS]

        for doc_type in DOC_TYPE_PRIORITY:
            for pattern in self._DOC_TYPE_PATTERNS[doc_type]:
                if pattern.search(head):
                    return doc_type

        logger.info(f"No document-type keyword found in heading area — defaulting to {DEFAULT_DOC_TYPE}.")
        return DEFAULT_DOC_TYPE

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
                "model": LOGO_CLASSIFY_MODEL,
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
                "max_tokens": LOGO_CLASSIFY_MAX_TOKENS,
            }).encode("utf-8")

            req = Request(
                OPENROUTER_API_URL,
                data=payload,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
            )
            with urlopen(req, timeout=API_TIMEOUT_SECONDS) as resp:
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
            req = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=API_TIMEOUT_SECONDS) as resp:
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
        tier = LLAMAPARSE_DEFAULT_TIER
        return tier if tier in self.VALID_TIERS else "agentic"

    def extract_json_only(self, pdf_path: Path, schema: List[Dict]) -> Dict[str, Any]:
        api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
        client = LlamaCloud(api_key=api_key)
        extraction_schema = {f.get("key"): {"type": "string"} for f in schema if f.get("key")}
        with open(pdf_path, "rb") as file:
            result = client.extraction.extract(upload_file=file, schema=extraction_schema)
        return dict(result.data) if hasattr(result, "data") else {}