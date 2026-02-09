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
        
        # 2. Convert to HTML with Table and Fenced Code Support
        html_body = markdown2.markdown(md_text, extras=["tables", "fenced-code-blocks"])
        
        # 3. Final structural wrap
        html = f"<!doctype html><html><head><meta charset='utf-8'></head><body>{html_body}</body></html>"
        return {"layout_html": html, "fields": [], "doc_type": "quotation"}

    def _parse_pdf_to_markdown(self, pdf_path: Path) -> str:
        api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
        if not api_key: raise RuntimeError("LLAMA_CLOUD_API_KEY must be set.")

        tier = self._resolve_tier()
        client = LlamaCloud(api_key=api_key)

        # UI/UX GUIDANCE: Move instructions to Agentic Options for SDK v1.x compatibility
        guidance = """
        This is a Purchase Order. 
        1. Keep the top header information (Order #, Dates, Addresses) in a 3-column grid layout.
        2. Format '包装要求' and '品质要求' as a structured grid or 2x2 box.
        3. Capture the very small text at the bottom (SAP codes like SAP-MM-0005*) as footer text.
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