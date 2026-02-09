import re
from typing import Iterable, List, Dict, Optional
from bs4 import BeautifulSoup
from feature.template_engine.interfaces.base_interfaces import IHTMLTransformer
from feature.template_engine.models.template_models import FormField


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
    return "text"

# Staff UI/UX Designer Professional Design System
DEFAULT_BASE_STYLE = """
:root {
    --doc-bg: #F3F4F6;
    --paper-bg: #FFFFFF;
    --text-main: #111827;
    --text-muted: #6B7280;
    --border-color: #E5E7EB;
}

body { 
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; 
    background-color: var(--doc-bg); 
    background-image: radial-gradient(#D1D5DB 0.5px, transparent 0.5px);
    background-size: 15px 15px;
    margin: 0; padding: 40px 20px;
    display: flex; flex-direction: column; align-items: center;
    color: var(--text-main);
}

.document-page {
    background: var(--paper-bg);
    width: 100%; max-width: 850px; min-height: 1100px;
    padding: 60px; box-shadow: 0 10px 30px rgba(0,0,0,0.12);
    box-sizing: border-box; margin-bottom: 40px;
    position: relative; display: flex; flex-direction: column;
}

/* UI FIX: Layout Grids (The address and header blocks) */
table { 
    border-collapse: collapse; width: 100%; 
    margin: 15px 0; font-size: 12px;
}

/* Automatically remove borders if the table is used for layout (no <th> headers) */
table:not(:has(th)) { border: none; margin-bottom: 10px; }
table:not(:has(th)) td { border: none; padding: 4px 8px; vertical-align: top; }

/* Professional Data Tables (The item list) */
th { 
    background: #F9FAFB; color: var(--text-muted); font-weight: 600; 
    text-transform: uppercase; font-size: 10px; letter-spacing: 0.05em; 
    border: 1px solid var(--border-color); text-align: left;
}
td { border: 1px solid var(--border-color); padding: 10px 12px; }
tr:hover td { background-color: #F8FAFC; }

/* High-fidelity Footer (SAP codes, Page numbers) */
.doc-footer-text {
    margin-top: auto; 
    padding-top: 40px;
    font-size: 10px;
    color: var(--text-muted);
    display: flex;
    justify-content: space-between;
    width: 100%;
}

.doc-header-text { margin-bottom: 25px; font-weight: bold; font-size: 20px; letter-spacing: -0.01em; }
p { margin: 0 0 10px 0; font-size: 12px; line-height: 1.6; }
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

    def postprocess_html(self, html_fragment: str) -> str:
        soup = self._ensure_full_document(html_fragment)
        self._strip_dangerous_tags(soup)
        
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
            field_type = (el.get("data-field-type") or "text").strip().lower()
            if field_type not in ("text", "date", "currency", "number", "table"):
                field_type = "text"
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
            field_type = (f.get("field_type") or "text").strip().lower()
            if field_type not in ("text", "date", "currency", "number", "table"):
                field_type = "text"
            validated.append(FormField(
                key=key,
                label=f.get("label") or key,
                value=str(f.get("value", "")),
                field_type=field_type,
            ))
        return validated

def postprocess_html(html_fragment: str) -> str:
    return HTMLPostprocessor().postprocess_html(html_fragment)