import re
from typing import Iterable, List, Dict, Optional
from bs4 import BeautifulSoup
from feature.template_engine.interfaces.base_interfaces import IHTMLTransformer
from feature.template_engine.models.template_models import FormField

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
        if not head: return
        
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
        if soup.find("html"): return soup
        wrapper = BeautifulSoup("<!doctype html><html><head></head><body></body></html>", "html.parser")
        wrapper.body.append(BeautifulSoup(html_fragment or "", "html.parser"))
        return wrapper

    def _strip_dangerous_tags(self, soup: BeautifulSoup) -> None:
        for tag_name in self.remove_tags:
            for el in soup.find_all(tag_name): el.decompose()

    def optimize_to_grid(self, raw_html: str) -> str:
        return self.postprocess_html(raw_html)

    def map_to_pydantic(self, raw_fields: List[Dict]) -> List[FormField]:
        # Minimal normalization to Pydantic models
        validated = []
        for index, f in enumerate(raw_fields or []):
            if not isinstance(f, dict): continue
            key = f.get("key") or f"field_{index}"
            validated.append(FormField(
                key=key, 
                label=f.get("label") or key, 
                value=str(f.get("value", "")), 
                field_type="text"
            ))
        return validated

def postprocess_html(html_fragment: str) -> str:
    return HTMLPostprocessor().postprocess_html(html_fragment)