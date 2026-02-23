from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, Any, List, Optional
from ..models.template_models import TemplateStructure, FormField
from shared.constants import DEFAULT_DOC_TYPE

class IPDFParser(ABC):
    """Interface for the Extraction Layer"""
    
    @abstractmethod
    def analyze_pdf_vision(self, pdf_path: Path, custom_prompt: Optional[str] = None, doc_type: str = DEFAULT_DOC_TYPE) -> Dict[str, Any]:
        """Extracts both layout_html and raw field data using Vision models.
        
        Args:
            pdf_path: Path to the PDF file.
            custom_prompt: Optional override for the extraction prompt.
            doc_type: Document type hint (quotation, invoice, purchase, receipt)
                      used to select a tailored extraction prompt.
        """
        pass

    @abstractmethod
    def extract_json_only(self, pdf_path: Path, schema: List[Dict]) -> Dict[str, Any]:
        """Optimized extraction: skips HTML generation, returns only field values."""
        pass

class IHTMLTransformer(ABC):
    """Interface for the Transformation Layer"""

    @abstractmethod
    def optimize_to_grid(self, raw_html: str) -> str:
        """Converts absolute positioned HTML to structural CSS Grid/Flexbox."""
        pass

    @abstractmethod
    def map_to_pydantic(self, raw_fields: List[Dict]) -> List[FormField]:
        """Normalizes and validates raw field data into Pydantic models."""
        pass

    def templatize_html(self, html: str) -> str:
        """Strip variable data (customer values, line-item content, amounts)
        from extracted HTML, leaving a blank template skeleton. Default: no-op."""
        return html

    def inject_logo(self, html: str, logo_data_uri: str) -> str:
        """Inject a company logo into the HTML document. Default: no-op."""
        return html

class ITemplateRepository(ABC):
    """Interface for the Loading Layer (Persistence)"""

    @abstractmethod
    def save_template_definition(self, user_id: str, html: str, fields: List[FormField], name: Optional[str], doc_type: str) -> str:
        """Persists the Master Template and returns a unique ID."""
        pass

    @abstractmethod
    def fetch_template(self, template_id: str) -> Dict[str, Any]:
        """Retrieves the Master Template skeleton and schema."""
        pass

class IDocumentHydrator(ABC):
    """Interface for the Loading Layer (Rendering)"""

    @abstractmethod
    def inject_data(self, html_skeleton: str, data: Dict[str, Any]) -> str:
        """Merges JSON data into the HTML data-field-key anchors."""
        pass
