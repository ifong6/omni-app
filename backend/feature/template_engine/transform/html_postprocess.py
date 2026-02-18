import re
from typing import Iterable, List, Dict, Optional
from bs4 import BeautifulSoup, NavigableString
from feature.template_engine.interfaces.base_interfaces import IHTMLTransformer
from feature.template_engine.models.template_models import FormField
from shared.constants import DEFAULT_FIELD_TYPE, VALID_FIELD_TYPES


def _slug(key: str) -> str:
    """Turn a label/header into snake_case key ."""
    # Keep letters, numbers, spaces, hyphens; collapse punctuation to space
    key = re.sub(r"[^\w\s\-]", " ", key, flags=re.UNICODE)
    key = re.sub(r"[\s_-]+", " ", key).strip().lower()
    key = re.sub(r"\s+", "_", key).strip("_")
    return key or "field"


def _infer_field_type_from_label(label: str) -> str:
    """Infer field_type from common label words (Chinese/English)."""
    lower = label.lower().strip()
    if any(k in lower for k in ("日期", "时间", "date", "time", "到货")):
        return "date"
    if any(k in lower for k in ("金额", "总计", "汇总", "税金", "price", "amount", "total", "单价", "unit price")):
        return "currency"
    if any(k in lower for k in ("数量", "quantity", "number")):
        return "number"
    return DEFAULT_FIELD_TYPE

# Spacing tuned to match dense Chinese business documents (purchase orders, invoices).
DEFAULT_BASE_STYLE = """
:root {
    --doc-bg: #F3F4F6;
    --paper-bg: #FFFFFF;
    --text-main: #111827;
    --text-muted: #6B7280;
    --border-color: #D1D5DB;
}

body { 
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans SC", "Microsoft YaHei", sans-serif; 
    background-color: var(--doc-bg); 
    background-image: radial-gradient(#D1D5DB 0.5px, transparent 0.5px);
    background-size: 15px 15px;
    margin: 0; padding: 20px 10px;
    display: flex; flex-direction: column; align-items: center;
    color: var(--text-main);
}

.document-page {
    background: var(--paper-bg);
    width: 100%; max-width: 850px; min-height: 1100px;
    padding: 36px 40px; box-shadow: 0 10px 30px rgba(0,0,0,0.12);
    box-sizing: border-box; margin-bottom: 20px;
    position: relative; display: flex; flex-direction: column;
}

/* ── Document title (采购订单) ── */
h1 { font-size: 22px; font-weight: 900; margin: 0 0 8px 0; }
h2, h3 { margin: 0 0 4px 0; font-size: 13px; }

/* ── Layout Tables (address/header grids — no <th>) ── */
table { 
    border-collapse: collapse; width: 100%; 
    margin: 4px 0; font-size: 12px;
}
table:not(:has(th)) { border: none; margin-bottom: 4px; }
table:not(:has(th)) td { border: none; padding: 2px 6px; vertical-align: top; line-height: 1.5; }

/* ── Data Tables (payment terms, line items — has <th>) ── */
th { 
    background: #F9FAFB; color: var(--text-main); font-weight: 600; 
    font-size: 11px; letter-spacing: 0.02em; 
    border: 1px solid var(--border-color); padding: 5px 8px;
}
td { border: 1px solid var(--border-color); padding: 5px 8px; vertical-align: middle; }

/* ── Footer (SAP codes, page numbers) ── */
.doc-footer-text {
    margin-top: auto; 
    padding-top: 16px;
    font-size: 9px;
    color: var(--text-muted);
    display: flex;
    justify-content: space-between;
    width: 100%;
}

/* ── Company Logo ── */
.doc-logo {
    display: block;
    margin-left: auto;      /* right-align inside the cell */
    margin-bottom: 4px;
    max-height: 60px;
    max-width: 200px;
    object-fit: contain;
}

.doc-header-text { margin-bottom: 8px; font-weight: bold; font-size: 20px; letter-spacing: -0.01em; }

p { margin: 0 0 4px 0; font-size: 12px; line-height: 1.5; }

/* ── Ordered & Unordered Lists ── */
ol, ul {
    margin: 2px 0 6px 0;
    padding-left: 22px;
    font-size: 12px;
    line-height: 1.6;
}
li {
    margin-bottom: 1px;
}
li > p { margin: 0; }
ol ol, ul ul, ol ul, ul ol {
    margin: 1px 0;
    padding-left: 18px;
    font-size: 11.5px;
}

/* ── Bold Section Headers ── */
strong { font-weight: 700; }

/* ── Dense Text / Terms Blocks ── */
.terms-block {
    font-size: 11px;
    line-height: 1.5;
    text-align: justify;
    margin: 4px 0;
}

/* ── Signature Grid ── */
.signature-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px 32px;
    margin-top: 12px;
    font-size: 12px;
}
/* When each signature was originally on its own line, keep a single-column stack
   to mirror the source document instead of forcing two signatures per row. */
.signature-grid.single-column {
    grid-template-columns: 1fr;
}
.signature-grid .sig-row {
    display: flex;
    align-items: baseline;
    gap: 6px;
    padding: 3px 0;
}
.signature-grid .sig-label {
    font-weight: 700;
    white-space: nowrap;
}
.signature-grid .sig-value {
    flex: 1;
    border-bottom: 1px solid var(--border-color);
    min-width: 100px;
    min-height: 18px;
}
"""

class HTMLPostprocessor(IHTMLTransformer):
    """
    Staff-level Postprocessor.
    Standardizes output into a professional digital document view.
    """
    def __init__(self, remove_tags=None, add_base_styles=True, base_style_css=None):
        self.remove_tags = set(remove_tags) if remove_tags else {"script", "iframe", "object", "embed"}
        self.add_base_styles = add_base_styles
        self.base_style_css = base_style_css or DEFAULT_BASE_STYLE

    # Signature / approval labels — universal across document types & languages.
    # Matches the label at the START of the line, followed by a colon.
    # Only includes terms that are UNAMBIGUOUSLY signature/approval fields
    # to avoid false positives on regular "Date:", "Name:" content.
    _SIGNATURE_LABELS = re.compile(
        r"^("
        # Chinese (simplified + traditional)
        r"制单人|审核|审批|厂商核实|报价方|客户确认|签署|"
        r"编制|核准|批准|验收|签名|签章|经办人|负责人|"
        r"制表|复核|盖章|甲方|乙方|丙方|买方|卖方|"
        r"製單人|審核|審批|報價方|客戶確認|簽署|經辦人|負責人|"
        # English (case-insensitive via the flag)
        r"prepared\s*by|approved\s*by|authorized\s*by|"
        r"checked\s*by|verified\s*by|confirmed\s*by|"
        r"reviewed\s*by|accepted\s*by|signed\s*by|"
        r"signature|client\s*signature|customer\s*signature|"
        r"issuer\s*signature|vendor\s*signature"
        r")\s*[：:]",
        re.IGNORECASE
    )

    # Regex to convert leftover markdown bold (**text**) that markdown2 missed
    # inside raw HTML blocks (e.g. <td>**Polygroup®**</td>).
    _RE_MD_BOLD = re.compile(r"\*\*(.+?)\*\*")

    def postprocess_html(self, html_fragment: str) -> str:
        # Pre-pass: convert any remaining **text** to <strong>text</strong>.
        # markdown2 skips markdown syntax inside raw HTML tags, so patterns
        # like <td>**供应商:**</td> survive as literal asterisks.
        html_fragment = self._RE_MD_BOLD.sub(r"<strong>\1</strong>", html_fragment)

        soup = self._ensure_full_document(html_fragment)
        self._strip_dangerous_tags(soup)
        self._format_signature_block(soup)
        self._infer_table_alignment(soup)

        # Wrap entire document body in the A4 Paper container
        if soup.body and not soup.find(class_="document-page"):
            inner_content = soup.body.decode_contents()
            soup.body.clear()
            page_div = soup.new_tag("div", attrs={"class": "document-page"})
            page_div.append(BeautifulSoup(inner_content, "html.parser"))
            soup.body.append(page_div)

        if self.add_base_styles:
            self._add_basic_head(soup)
        return str(soup)

    # ------------------------------------------------------------------
    # Signature block: detect signature-like lines and wrap them in a
    # structured .signature-grid layout.  Handles two cases:
    #   A) Each signature on its own <p>/<div>
    #   B) All signatures inside one <p> separated by <br> tags
    #      (caused by markdown2 break-on-newline).
    #      Uses regex on inner HTML to split reliably because
    #      html.parser mis-nests content inside unclosed <br> tags.
    # ------------------------------------------------------------------
    _RE_BR_SPLIT = re.compile(r"<br\s*/?>", re.IGNORECASE)

    def _format_signature_block(self, soup: BeautifulSoup) -> None:
        sig_lines: list[str] = []
        # Track whether any host block contributed multiple signature lines; this
        # strongly suggests a side‑by‑side / multi-column signature layout in the
        # source document (e.g. two companies or roles on the same line).
        multi_per_host = False
        host_tags: list = []  # tags to remove after building the grid

        for tag in soup.find_all(["p", "div"]):
            text = tag.get_text(strip=True)
            if not text:
                continue

            # Case A: entire tag is a single signature line (no <br>)
            inner_html = tag.decode_contents()
            has_br = bool(self._RE_BR_SPLIT.search(inner_html))

            if not has_br and self._SIGNATURE_LABELS.match(text):
                sig_lines.append(text)
                host_tags.append(tag)
                continue

            # Case B: tag contains <br>-separated lines
            if has_br:
                # Strip HTML tags from each fragment to get plain text
                fragments = []
                for chunk in self._RE_BR_SPLIT.split(inner_html):
                    plain = BeautifulSoup(chunk, "html.parser").get_text(strip=True)
                    if plain:
                        fragments.append(plain)
                matched = [f for f in fragments if self._SIGNATURE_LABELS.match(f)]
                if len(matched) >= 2:
                    sig_lines.extend(matched)
                    host_tags.append(tag)
                    multi_per_host = True

        if len(sig_lines) < 2:
            return

        # Build the grid container.
        # If each signature line came from its own block (no multi_per_host),
        # we keep a single-column stack to mirror the “one line per signature”
        # layout from the original document.  Only when a block clearly carried
        # multiple signature lines do we allow a two-column grid.
        grid_classes = ["signature-grid"]
        if not multi_per_host:
            grid_classes.append("single-column")
        grid = soup.new_tag("div", attrs={"class": " ".join(grid_classes)})
        for line in sig_lines:
            parts = re.split(r"[：:]", line, maxsplit=1)
            label_text = parts[0].strip()
            value_text = parts[1].strip() if len(parts) > 1 else ""

            row = soup.new_tag("div", attrs={"class": "sig-row"})
            label_el = soup.new_tag("span", attrs={"class": "sig-label"})
            label_el.string = f"{label_text}:"
            value_el = soup.new_tag("span", attrs={"class": "sig-value"})
            value_el.string = value_text or "\u00a0"
            row.append(label_el)
            row.append(value_el)
            grid.append(row)

        # Insert grid before first host, then remove originals
        host_tags[0].insert_before(grid)
        for tag in host_tags:
            tag.decompose()

    # ------------------------------------------------------------------
    # Table alignment: respect whatever the original PDF had.
    # If the parsed HTML already carries alignment (inline style or
    # align attribute), keep it.  Otherwise detect centered content
    # heuristically and apply center only when warranted.
    # ------------------------------------------------------------------
    def _infer_table_alignment(self, soup: BeautifulSoup) -> None:
        """
        For each data table (has <th>), check whether the headers already
        carry explicit alignment from the parser (inline style or align attr).
        If they do, preserve it.  If not, inspect the content: short numeric /
        single-word headers get centered; long descriptive headers stay left.
        Apply the same alignment to the corresponding <td> column.
        """
        for table in soup.find_all("table"):
            thead = table.find("thead") or table.find("tr")
            if not thead:
                continue
            ths = thead.find_all("th")
            if not ths:
                continue

            col_alignments: list[str] = []
            for th in ths:
                # 1. Explicit inline style wins
                style = (th.get("style") or "")
                if "text-align" in style:
                    match = re.search(r"text-align\s*:\s*(\w+)", style)
                    col_alignments.append(match.group(1) if match else "left")
                    continue

                # 2. Legacy HTML align attribute
                align_attr = (th.get("align") or "").strip().lower()
                if align_attr in ("center", "right", "left"):
                    col_alignments.append(align_attr)
                    continue

                # 3. Heuristic: center short / numeric headers, left-align long ones
                text = th.get_text(strip=True)
                is_short = len(text) <= 6  # e.g. "数量", "单位", "币别", "PC"
                col_alignments.append("center" if is_short else "left")

            # Apply alignment to headers
            for th, align in zip(ths, col_alignments):
                existing = th.get("style") or ""
                if "text-align" not in existing:
                    th["style"] = f"{existing}; text-align: {align};" if existing else f"text-align: {align};"

            # Apply matching alignment to body cells
            tbody = table.find("tbody")
            if not tbody:
                continue
            for tr in tbody.find_all("tr"):
                tds = tr.find_all("td")
                for i, td in enumerate(tds):
                    if i >= len(col_alignments):
                        break
                    existing = td.get("style") or ""
                    if "text-align" not in existing:
                        td["style"] = f"{existing}; text-align: {col_alignments[i]};" if existing else f"text-align: {col_alignments[i]};"

    def _add_basic_head(self, soup: BeautifulSoup) -> None:
        head = soup.find("head")
        if not head:
            # Create head tag if it doesn't exist
            html_tag = soup.find("html")
            if html_tag:
                head = soup.new_tag("head")
                html_tag.insert(0, head)
            else:
                return
        
        # FIXED: Corrected attribute handling to avoid argument collision
        if not head.find("meta", attrs={"name": "viewport"}):
            head.append(soup.new_tag("meta", attrs={"name": "viewport", "content": "width=device-width, initial-scale=1"}))
            
        if not head.find("meta", attrs={"charset": True}):
            head.insert(0, soup.new_tag("meta", charset="utf-8"))
            
        if not head.find("style", attrs={"data-omnigence": "base"}):
            style = soup.new_tag("style", attrs={"data-omnigence": "base"})
            style.string = self.base_style_css
            head.append(style)

    def _ensure_full_document(self, html_fragment: str) -> BeautifulSoup:
        soup = BeautifulSoup(html_fragment or "", "html.parser")
        html_tag = soup.find("html")
        
        if html_tag:
            # Ensure head and body tags exist even if html tag is present
            if not soup.find("head"):
                head = soup.new_tag("head")
                html_tag.insert(0, head)
            if not soup.find("body"):
                body = soup.new_tag("body")
                html_tag.append(body)
            return soup
        
        # Create full document structure if html tag is missing
        wrapper = BeautifulSoup("<!doctype html><html><head></head><body></body></html>", "html.parser")
        wrapper.body.append(BeautifulSoup(html_fragment or "", "html.parser"))
        return wrapper

    def _strip_dangerous_tags(self, soup: BeautifulSoup) -> None:
        for tag_name in self.remove_tags:
            for el in soup.find_all(tag_name): el.decompose()

    def optimize_to_grid(self, raw_html: str) -> str:
        return self.postprocess_html(raw_html)

    # ------------------------------------------------------------------
    # Templatize: strip variable data so only the blank skeleton remains.
    # ------------------------------------------------------------------

    # Labels that are STRUCTURAL (part of the template) — their adjacent
    # value text is what gets blanked.  Matches any <strong> whose text
    # content ends with a colon (half- or full-width).
    _RE_LABEL_COLON = re.compile(r'[：:]\s*$')

    # Summary / total row keywords — these rows keep their label but get
    # their amount cells blanked.  Universal across languages.
    _SUMMARY_ROW_RE = re.compile(
        r'(?:sub\s*-?\s*total|total|tax|sales\s+tax|grand\s+total|amount\s+due|'
        r'balance|discount|shipping|freight|discounts|'
        r'合計|總計|小計|稅額?|折扣|運費|应付|應付|合计|总计|小计|税额?|运费)',
        re.IGNORECASE,
    )

    # Maximum number of empty placeholder rows to keep in line-item tables.
    _MAX_EMPTY_ROWS = 3

    # Customer / recipient labels whose adjacent VALUE should be blanked
    # during templatization. Covers English and Chinese variants across
    # quotations, invoices, purchase orders, and receipts.
    #
    # NOTE: Phone, email, and fax are included here because these labels
    # appear as standalone fields in the *customer* section of the document.
    # Company phone/email lives in the header block or footer and is
    # protected by _is_inside_company_block().
    _CUSTOMER_FIELD_RE = re.compile(
        r'(?:'
        # English — identity
        r'customer\s*name|client\s*name|client|customer|'
        r'bill\s*to|ship\s*to|sold\s*to|deliver\s*to|'
        r'attn|attention|contact\s*person|recipient|'
        # English — address
        r'address|shipping\s*address|billing\s*address|delivery\s*address|'
        r'received\s*from|payer|'
        # English — contact details
        r'phone|telephone|tel|mobile|cell|'
        r'e-?mail|fax|facsimile|'
        # Chinese (traditional + simplified) — identity
        r'客戶名稱|客户名称|客戶|客户|'
        r'收件人|聯繫人|联系人|聯絡人|联络人|'
        # Chinese — address
        r'地址|送貨地址|送货地址|帳單地址|账单地址|'
        r'工地地址|交貨地址|交货地址|'
        r'致|茲收到|兹收到|付款方|購買方|购买方|'
        # Chinese — contact details
        r'電話|电话|手機|手机|傳真|传真|電郵|电邮'
        r')\s*[：:]?\s*$',
        re.IGNORECASE,
    )

    def templatize_html(self, html: str) -> str:
        """Strip variable data from extracted HTML to produce a blank template.

        Preserves:
          - Company / issuer identity (header block)
          - Document structure, labels, and section headings
          - Table column headers
          - Summary-row labels (Total, Tax, etc.)
          - Footer / legalese

        Clears:
          - Customer / payer field values (name, address, contact)
          - Line-item table body data (quantities, descriptions, amounts)
          - Totals / amount values (keeps the label)
        """
        soup = BeautifulSoup(html, "html.parser")
        self._blank_labeled_field_values(soup)
        self._blank_customer_fields(soup)
        self._blank_data_table_rows(soup)
        return str(soup)

    def _blank_labeled_field_values(self, soup: BeautifulSoup) -> None:
        """Remove values after ``<strong>Label:</strong>`` patterns.

        Walks siblings after each label-ending-with-colon ``<strong>`` tag
        and replaces the immediately following text node with whitespace.
        Stops at ``<br>``, another ``<strong>``, or a block-level element so
        that only the value — not subsequent structure — is affected.
        """
        for strong in soup.find_all("strong"):
            label_text = strong.get_text(strip=True)
            if not self._RE_LABEL_COLON.search(label_text):
                continue

            sibling = strong.next_sibling
            while sibling:
                if isinstance(sibling, NavigableString):
                    if str(sibling).strip():
                        sibling.replace_with(' ')
                    break
                name = getattr(sibling, 'name', None)
                if name in ('br', 'strong', 'p', 'div', 'table', 'td', 'th'):
                    break
                sibling = sibling.next_sibling

    @staticmethod
    def _is_inside_company_block(element) -> bool:
        """Return True if *element* sits inside a company/issuer block.

        Company identity is preserved during templatization.  We detect it by
        checking whether any ancestor has one of the known structural markers:

        - ``class="doc-footer-text"``  — LlamaIndex footer capture
        - ``class="doc-header-text"``  — LlamaIndex header capture
        - ``style`` containing ``text-align:right`` or ``text-align: right``
          on a ``<td>`` — company info cell in layout tables is typically
          right-aligned while the customer block is left-aligned.
        """
        for parent in element.parents:
            if parent is None or parent.name is None:
                break
            cls = " ".join(parent.get("class", []))
            if "doc-footer-text" in cls or "doc-header-text" in cls:
                return True
            # Right-aligned <td> is the company identity cell
            if parent.name == "td":
                style = (parent.get("style") or "").replace(" ", "")
                if "text-align:right" in style:
                    return True
        return False

    def _blank_customer_fields(self, soup: BeautifulSoup) -> None:
        """Blank customer name, address, phone, email, and fax values.

        Handles three common patterns that LlamaIndex produces:

        1. **Layout-table cells** — label in one ``<td>``, value in the next:
           ``<td>Customer Name:</td><td>Emma Zhang</td>``
           ``<td>Phone</td><td>408 818 0476</td>``

        2. **Plain-text "Label: value"** without ``<strong>`` wrapping:
           ``<p>Customer Name: Emma Zhang<br/>Address: 123 Main St</p>``

        3. **``<strong>`` labels already handled** by ``_blank_labeled_field_values``
           are skipped here to avoid double-processing.

        Company phone/email/fax (in header or footer blocks) is protected
        by ``_is_inside_company_block`` and will NOT be blanked.
        """
        # --- Pattern 1: label-td / value-td in layout tables ---
        for td in soup.find_all("td"):
            cell_text = td.get_text(strip=True)
            if not cell_text:
                continue
            if not self._CUSTOMER_FIELD_RE.search(cell_text):
                continue
            # Protect company identity block
            if self._is_inside_company_block(td):
                continue
            # Blank the next sibling <td> (the value cell)
            next_td = td.find_next_sibling("td")
            if next_td:
                next_td.clear()

        # --- Pattern 2: plain-text "Label: value" in <p> / block elements ---
        for tag in soup.find_all(["p", "div"]):
            # Protect company/footer blocks
            if self._is_inside_company_block(tag):
                continue

            direct_text = tag.find(string=True, recursive=False)
            if not direct_text:
                continue

            text = str(direct_text)
            # Look for "Customer Name: value" or "Phone: value" as plain text
            for line in text.split('\n'):
                stripped = line.strip()
                if not stripped:
                    continue
                # Split on first colon
                colon_pos = max(stripped.find(':'), stripped.find('：'))
                if colon_pos < 0:
                    continue
                label_part = stripped[:colon_pos + 1].strip()
                if self._CUSTOMER_FIELD_RE.search(label_part):
                    # Replace the value portion (after colon) with empty
                    new_text = text.replace(
                        stripped,
                        stripped[:colon_pos + 1] + ' '
                    )
                    direct_text.replace_with(new_text)
                    # Re-fetch since we mutated
                    direct_text = tag.find(string=True, recursive=False)
                    if not direct_text:
                        break
                    text = str(direct_text)

    def _blank_data_table_rows(self, soup: BeautifulSoup) -> None:
        """Clear body rows in line-item tables (those with ``<thead>``).

        - Normal data rows: all ``<td>`` content is cleared; excess empty
          rows beyond ``_MAX_EMPTY_ROWS`` are removed entirely.
        - Summary rows (Total, Tax, …): the label cell is kept, but
          neighbouring amount cells are blanked.

        Also processes layout tables (no ``<thead>``): any row whose text
          matches summary keywords (Total, Discounts, Grand total, etc.) has
          its amount cells blanked so only the labels remain.
        """
        for table in soup.find_all("table"):
            thead = table.find("thead")
            has_data_table = thead and thead.find("th")
            tbody = table.find("tbody")
            rows = list((tbody or table).find_all("tr", recursive=False))

            if has_data_table and tbody:
                empty_count = 0
                for tr in rows:
                    tds = tr.find_all("td", recursive=False)
                    row_text = tr.get_text(strip=True)

                    if self._SUMMARY_ROW_RE.search(row_text):
                        for td in tds:
                            cell_text = td.get_text(strip=True)
                            if cell_text and not self._SUMMARY_ROW_RE.search(cell_text):
                                td.clear()
                    else:
                        for td in tds:
                            td.clear()
                        empty_count += 1
                        if empty_count > self._MAX_EMPTY_ROWS:
                            tr.decompose()
            else:
                # Layout table (no thead): only blank summary-row value cells
                for tr in rows:
                    tds = tr.find_all("td", recursive=False)
                    row_text = tr.get_text(strip=True)
                    if self._SUMMARY_ROW_RE.search(row_text):
                        for td in tds:
                            cell_text = td.get_text(strip=True)
                            if cell_text and not self._SUMMARY_ROW_RE.search(cell_text):
                                td.clear()

    def inject_logo(self, html: str, logo_data_uri: str) -> str:
        """
        Inject a company logo <img> into the company-info cell of the header
        layout table, replacing the first text line (brand name) that the logo
        already contains visually.

        Falls back to prepending the logo at the top of .document-page if no
        suitable header cell is found.
        """
        if not logo_data_uri:
            return html

        soup = BeautifulSoup(html, "html.parser")
        doc_page = soup.find(class_="document-page")
        if not doc_page:
            return html

        logo_img = soup.new_tag("img", attrs={
            "src": logo_data_uri,
            "class": "doc-logo",
            "alt": "Company Logo",
        })

        # --- Try to locate the company-info cell in the first layout table ---
        # Layout tables have no <thead>/<th>.  The company block is typically
        # the right-aligned (or last) cell of the first row.
        target_cell = None
        for table in doc_page.find_all("table"):
            if table.find("thead") or table.find("th"):
                continue  # skip data tables
            first_row = table.find("tr")
            if not first_row:
                continue
            cells = first_row.find_all("td")
            if not cells:
                continue
            # Prefer an explicitly right-aligned cell
            for cell in cells:
                style = (cell.get("style") or "").replace(" ", "")
                if "text-align:right" in style:
                    target_cell = cell
                    break
            # Fallback: last cell when there are at least two columns
            if not target_cell and len(cells) > 1:
                target_cell = cells[-1]
            if target_cell:
                break

        if target_cell:
            # Remove the first visual line (brand text) before the first <br>.
            # This is generic: we don't assume any specific company name, and
            # it works whether that line is plain text or wrapped in tags
            # like <strong>Brand</strong>.
            inner = target_cell.decode_contents()
            # Split on the FIRST <br> tag.  Regex is generic and does not
            # hard-code any company name; it only treats the content before
            # the first <br> as the brand line.
            parts = re.split(r"<br\s*/?>", inner, flags=re.IGNORECASE)
            if len(parts) > 1:
                # Drop the first fragment; keep the rest (addresses, phones, etc.)
                remainder_html = "<br/>".join(p for p in parts[1:] if p.strip())
            else:
                # No <br> found — be conservative and keep the original text
                remainder_html = inner

            # Rebuild the cell: logo → remaining text lines (if any)
            target_cell.clear()
            target_cell.append(logo_img)
            if remainder_html:
                target_cell.append(BeautifulSoup(remainder_html, "html.parser"))
        else:
            # Fallback: prepend logo at the top of the page
            doc_page.insert(0, logo_img)

        return str(soup)

    def extract_fields_from_html(self, html: str) -> List[Dict]:
        """
        Derive field definitions from HTML when the PDF extractor returns no fields.
        Finds: data-field-key elements, label:value cells in tables, and tables with thead/th.
        """
        soup = BeautifulSoup(html or "", "html.parser")
        seen_keys: set = set()
        out: List[Dict] = []

        # 1. Elements with data-field-key (form fields, totals, etc.)
        for el in soup.find_all(attrs={"data-field-key": True}):
            key = (el.get("data-field-key") or "").strip()
            if not key or key in seen_keys:
                continue
            seen_keys.add(key)
            label = el.get("data-label") or ""
            if not label and el.find_previous_sibling():
                label = (el.find_previous_sibling().get_text(separator=" ", strip=True) or "")[:80]
            if not label:
                label = key.replace("_", " ").title()
            field_type = (el.get("data-field-type") or DEFAULT_FIELD_TYPE).strip().lower()
            if field_type not in VALID_FIELD_TYPES:
                field_type = DEFAULT_FIELD_TYPE
            out.append({"key": key, "label": label, "value": "", "field_type": field_type})

        # 2. Tables WITHOUT thead: treat cells like "订单号: value" or "付款方式:" as single fields
        for table in soup.find_all("table"):
            if table.find("thead"):
                continue
            for td in table.find_all("td"):
                text = (td.get_text(separator=" ", strip=True) or "").strip()
                if not text or len(text) > 200:
                    continue
                # Match "label: ..." or "label： ..." (half-width or full-width colon)
                match = re.match(r"^(.+?)\s*[：:]\s*(.*)$", text)
                if not match:
                    continue
                label = match.group(1).strip()
                if not label or len(label) > 60:
                    continue
                key = _slug(label)
                if not key or key in seen_keys:
                    continue
                seen_keys.add(key)
                field_type = _infer_field_type_from_label(label)
                out.append({"key": key, "label": label, "value": "", "field_type": field_type})

        # 3. Paragraphs / blocks with "label:" or "label：" (e.g. <strong>备注:</strong>)
        for tag in soup.find_all(["p", "div"]):
            text = (tag.get_text(separator=" ", strip=True) or "").strip()
            if not text or len(text) > 300:
                continue
            match = re.match(r"^(.+?)\s*[：:]\s*", text)
            if not match:
                continue
            label = match.group(1).strip()
            # Strip common wrappers like "备注" from "备注:"
            if not label or len(label) > 60:
                continue
            key = _slug(label)
            if not key or key in seen_keys:
                continue
            seen_keys.add(key)
            field_type = _infer_field_type_from_label(label)
            out.append({"key": key, "label": label, "value": "", "field_type": field_type})

        # 4. Tables with thead -> one table field per table
        for idx, table in enumerate(soup.find_all("table")):
            thead = table.find("thead")
            if not thead:
                continue
            ths = thead.find_all("th")
            if not ths:
                continue
            key = f"line_items" if idx == 0 else f"table_{idx}"
            if key in seen_keys:
                key = f"table_{idx}"
            seen_keys.add(key)
            columns = []
            for i, th in enumerate(ths):
                col_text = th.get_text(separator=" ", strip=True) or f"Column {i + 1}"
                col_key = _slug(col_text) or f"col_{i}"
                columns.append({"header_text": col_text, "semantic_key": col_key})
            out.append({
                "key": key,
                "label": key.replace("_", " ").title(),
                "value": "",
                "field_type": "table",
                "columns": columns,
            })

        return out

    def map_to_pydantic(self, raw_fields: List[Dict]) -> List[FormField]:
        # Minimal normalization to Pydantic models
        validated = []
        for index, f in enumerate(raw_fields or []):
            if not isinstance(f, dict): continue
            key = f.get("key") or f"field_{index}"
            field_type = (f.get("field_type") or DEFAULT_FIELD_TYPE).strip().lower()
            if field_type not in VALID_FIELD_TYPES:
                field_type = DEFAULT_FIELD_TYPE
            validated.append(FormField(
                key=key,
                label=f.get("label") or key,
                value=str(f.get("value", "")),
                field_type=field_type,
            ))
        return validated

def postprocess_html(html_fragment: str) -> str:
    return HTMLPostprocessor().postprocess_html(html_fragment),