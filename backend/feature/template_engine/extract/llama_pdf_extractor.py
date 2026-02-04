import os
import base64
import logging
from pathlib import Path
from typing import Dict, Any, List
import re
import requests
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential

from backend.feature.template_engine.interfaces.base_interfaces import IPDFExtractor
from backend.feature.template_engine.models.template_models import TemplateStructure
from llama_cloud_services import LlamaExtract
from llama_cloud import ExtractConfig, ExtractMode

logger = logging.getLogger(__name__)

_OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
_MODEL = "google/gemini-2.5-flash"

_HTML_SYSTEM_PROMPT = """\
# ... (existing prompt unchanged) ...
"""

_EXTRACT_SYSTEM_PROMPT = """\
# ... (existing prompt unchanged) ...
"""

class LlamaPDFExtractor(IPDFExtractor):
    def __init__(self, openrouter_api_key: str = None, llama_cloud_api_key: str = None):
        self.openrouter_api_key = openrouter_api_key or os.environ.get("OPENROUTER_API_KEY")
        self.llama_cloud_api_key = llama_cloud_api_key or os.environ.get("LLAMA_CLOUD_API_KEY")

        if not self.openrouter_api_key or not self.llama_cloud_api_key:
            raise RuntimeError("API keys for OpenRouter and LlamaCloud must be set.")

        self.llama_extract = LlamaExtract(api_key=self.llama_cloud_api_key)

    def analyze_pdf_vision(self, pdf_path: Path) -> Dict[str, Any]:
        """Extracts, transforms, and validates both layout_html and raw field data."""
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF not found at {pdf_path}")

        # 1. Extract (with retries)
        raw_extraction_result = self._extract_with_llama(pdf_path, TemplateStructure)
        
        # 2. Transform the HTML part
        try:
            raw_html = self.generate_html_from_pdf(pdf_path)
            clean_html = self._transform_and_validate_html(raw_html)
        except Exception as e:
            logger.warning("HTML generation/transformation failed: %s", e)
            clean_html = ""

        # 3. Validate the anemic data part
        data_to_validate = {k: v for k, v in raw_extraction_result.items() if k != 'layout_html'}
        validated_data = TemplateStructure(**data_to_validate)

        final_data = validated_data.model_dump()
        final_data['layout_html'] = clean_html
        
        return final_data

    def _transform_and_validate_html(self, raw_html: str) -> str:
        """
        Cleans, validates, and transforms the raw HTML from the LLM.
        - Parses the HTML with BeautifulSoup to ensure validity.
        - Strips absolute positioning CSS.
        - Fixes documents that are missing html/body tags.
        """
        if not raw_html:
            return ""

        soup = BeautifulSoup(raw_html, 'html.parser')

        # 1. Remove absolute positioning styles
        for element in soup.find_all(style=True):
            style = element.get('style', '')
            style = re.sub(r'position:\s*absolute;?\s*'', '', style, flags=re.IGNORECASE)
            style = re.sub(r'top:\s*\d+(\.?\d+)?(px|pt|em|rem|%);?\s*'', '', style, flags=re.IGNORECASE)
            style = re.sub(r'left:\s*\d+(\.?\d+)?(px|pt|em|rem|%);?\s*'', '', style, flags=re.IGNORECASE)
            if style.strip():
                element['style'] = style.strip()
            else:
                del element['style']

        # 2. Ensure the document has a complete structure
        if not soup.find('html'):
            html_tag = soup.new_tag('html')
            body_tag = soup.new_tag('body')
            # Move all top-level elements into the body
            for element in list(soup.children):
                body_tag.append(element.extract())
            html_tag.append(body_tag)
            soup.append(html_tag)
        
        return str(soup)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
    def _extract_with_llama(self, pdf_path: Path, data_schema: Any) -> Dict:
        """Extract template data using LlamaCloud."""
        try:
            result = self.llama_extract.extract(
                files=[str(pdf_path)],
                data_schema=data_schema,
                config=ExtractConfig(
                    use_reasoning=True,
                    cite_sources=True,
                    extraction_mode=ExtractMode.MULTIMODAL,
                    invalidate_cache=True,
                    system_prompt=_EXTRACT_SYSTEM_PROMPT,
                ),
            )
        except Exception as e:
            logger.error(f"LlamaCloud extraction failed after retries: {str(e)}", exc_info=True)
            raise RuntimeError(f"LlamaCloud extraction failed: {str(e)}") from e
        
        data = result.data
        if hasattr(data, "model_dump"):
            return data.model_dump()
        return dict(data)

    # ... (generate_html_from_pdf and extract_json_only remain unchanged) ...
