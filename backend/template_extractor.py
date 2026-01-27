"""
Template Extractor
Extracts template structure (headers/fields) from PDFs without storing actual values.
Used to build reusable form templates.
"""
import os
from pathlib import Path
from typing import List, Dict, Optional
from pydantic import BaseModel, Field

from dotenv import load_dotenv
from llama_cloud_services import LlamaExtract
from llama_cloud import ExtractConfig, ExtractMode

# Load environment
base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=False)
load_dotenv(dotenv_path=base_dir / ".env.local", override=True)

if "LLAMA_CLOUD_API_KEY" not in os.environ:
    raise RuntimeError(
        "LLAMA_CLOUD_API_KEY is not set. Add it to .env.local or .env in the project folder."
    )

llama_extract = LlamaExtract()

# Template Field Schema - defines structure only (no values)
class TemplateField(BaseModel):
    """A single field in a template - structure only, no values"""
    key: str = Field(description="Canonical internal key (e.g., 'customer_name', 'total_amount')")
    label: str = Field(description="UI-facing label (e.g., 'Customer Name', 'Total Amount')")
    source_header: Optional[str] = Field(default=None, description="Original PDF header text (e.g., 'Bill To', 'Total')")
    field_type: str = Field(description="Field type: text, number, date, currency, textarea, select")
    required: bool = Field(default=False, description="Whether this field is required")
    section: Optional[str] = Field(default=None, description="Section/group name (e.g., 'Header', 'Customer', 'Totals')")
    order_index: int = Field(default=0, description="Display order (lower numbers first)")

class TemplateStructure(BaseModel):
    """Template structure extracted from PDF - headers/fields only, no values"""
    doc_type: str = Field(description="Document type: quotation, invoice, receipt, contract, purchase-order")
    fields: List[TemplateField] = Field(description="List of fields/headers found in the document")
    layout_html: Optional[str] = Field(default=None, description="HTML layout/structure of the document")
    metadata: Dict = Field(default_factory=dict, description="Additional metadata (page count, dimensions, etc.)")

# System prompt for template extraction (structure only, no values)
template_extraction_prompt = """Extract ONLY the structure and headers from this document. 
Do NOT extract actual values or data.
Identify:
- Field names/headers (e.g., "Customer Name", "Date", "Total")
- Field types (text, number, date, currency, etc.)
- Field groupings/sections (Header, Customer Info, Line Items, Totals, etc.)
- Field order/position
- Whether fields are required

Return the structure as a list of fields with their properties, but NO actual values."""

template_config = ExtractConfig(
    use_reasoning=True,
    cite_sources=True,
    extraction_mode=ExtractMode.MULTIMODAL,
    invalidate_cache=True,
    system_prompt=template_extraction_prompt,
)

def extract_template_structure(pdf_path: str | Path, doc_type: str = "quotation") -> Dict:
    """
    Extract template structure (headers/fields) from a PDF file.
    This extracts ONLY the structure, not actual values.
    
    Args:
        pdf_path: Path to the PDF file
        doc_type: Document type (quotation, invoice, receipt, contract, purchase-order)
    
    Returns:
        Dictionary containing template structure:
        {
            'doc_type': 'quotation',
            'fields': [
                {
                    'key': 'customer_name',
                    'label': 'Customer Name',
                    'source_header': 'Bill To',
                    'field_type': 'text',
                    'required': True,
                    'section': 'Customer',
                    'order_index': 1
                },
                ...
            ],
            'layout_html': '...HTML structure...',
            'metadata': {...}
        }
    """
    pdf_path = Path(pdf_path)
    
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found at {pdf_path}")
    
    # Extract template structure using LlamaCloud
    filing_info = llama_extract.extract(
        files=[str(pdf_path)],
        data_schema=TemplateStructure,
        config=template_config,
    )
    
    # Convert to dict
    data = filing_info.data
    if hasattr(data, 'model_dump'):
        template_data = data.model_dump()
    elif isinstance(data, dict):
        template_data = data
    else:
        template_data = dict(data) if hasattr(data, '__dict__') else data
    
    # Get HTML layout if available
    html_content = None
    if hasattr(filing_info, 'html') and filing_info.html:
        html_content = filing_info.html
    elif hasattr(filing_info, 'markdown') and filing_info.markdown:
        html_content = filing_info.markdown
    
    # Convert PDF to HTML if needed (for layout)
    if not html_content:
        try:
            import fitz
            doc = fitz.open(str(pdf_path))
            html_parts = []
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text("html")
                if text.strip().startswith('<'):
                    html_parts.append(text)
            doc.close()
            if html_parts:
                html_content = '\n'.join(html_parts)
        except ImportError:
            pass  # PyMuPDF not available
        except Exception as e:
            print(f"Warning: Could not extract HTML layout: {e}")
    
    # Sanitize HTML if available
    if html_content:
        try:
            from html_sanitizer import sanitize_html
            html_content = sanitize_html(html_content)
        except Exception as e:
            print(f"Warning: HTML sanitization failed: {e}")
            html_content = None
    
    # Build result
    result = {
        'doc_type': doc_type,
        'fields': template_data.get('fields', []),
        'layout_html': html_content,
        'metadata': {
            'page_count': None,  # Will be set if available
            'extracted_at': None  # Will be set by caller
        }
    }
    
    return result


def match_template_to_structure(pdf_structure: Dict, existing_templates: List[Dict]) -> Optional[Dict]:
    """
    Match a PDF structure to an existing template.
    Uses field matching (keys, labels, types) to find the best match.
    
    Args:
        pdf_structure: Structure extracted from PDF
        existing_templates: List of existing templates to match against
    
    Returns:
        Best matching template or None if no good match found
    """
    if not existing_templates:
        return None
    
    pdf_fields = {f.get('key', ''): f for f in pdf_structure.get('fields', [])}
    pdf_field_keys = set(pdf_fields.keys())
    
    best_match = None
    best_score = 0
    
    for template in existing_templates:
        template_fields = {f.get('key', ''): f for f in template.get('fields', [])}
        template_field_keys = set(template_fields.keys())
        
        # Calculate match score
        # Count matching field keys
        matching_keys = pdf_field_keys.intersection(template_field_keys)
        match_score = len(matching_keys) / max(len(pdf_field_keys), len(template_field_keys), 1)
        
        if match_score > best_score and match_score > 0.5:  # At least 50% match
            best_score = match_score
            best_match = template
    
    return best_match


def autofill_template(template: Dict, extracted_data: Dict) -> Dict:
    """
    Auto-fill a template with extracted data.
    Maps extracted data fields to template fields by key.
    
    Args:
        template: Template structure with fields
        extracted_data: Extracted data from PDF
    
    Returns:
        Filled template with values:
        {
            'template_id': '...',
            'fields': [
                {
                    'key': 'customer_name',
                    'label': 'Customer Name',
                    'value': 'ABC Company',  # Filled from extracted_data
                    'field_type': 'text',
                    ...
                },
                ...
            ],
            'layout_html': '...',
            'filled_at': '...'
        }
    """
    filled_fields = []
    template_fields = template.get('fields', [])
    
    # Create a mapping of extracted data (flatten nested structures)
    data_map = _flatten_dict(extracted_data)
    
    for field in template_fields:
        field_key = field.get('key', '')
        
        # Try to find matching value in extracted data
        value = None
        if field_key in data_map:
            value = data_map[field_key]
        else:
            # Try case-insensitive match
            for data_key, data_value in data_map.items():
                if data_key.lower() == field_key.lower():
                    value = data_value
                    break
        
        # Create filled field
        filled_field = field.copy()
        filled_field['value'] = value
        filled_fields.append(filled_field)
    
    return {
        'template_id': template.get('id'),
        'template_name': template.get('name'),
        'doc_type': template.get('doc_type'),
        'fields': filled_fields,
        'layout_html': template.get('layout_html'),
        'filled_at': None  # Will be set by caller
    }


def _flatten_dict(data: Dict, parent_key: str = '', sep: str = '_') -> Dict:
    """
    Flatten a nested dictionary.
    Example: {'customer': {'name': 'ABC'}} -> {'customer_name': 'ABC'}
    """
    items = []
    for k, v in data.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(_flatten_dict(v, new_key, sep=sep).items())
        elif isinstance(v, list):
            # Handle lists (e.g., line_items)
            for i, item in enumerate(v):
                if isinstance(item, dict):
                    items.extend(_flatten_dict(item, f"{new_key}_{i}", sep=sep).items())
                else:
                    items.append((f"{new_key}_{i}", item))
        else:
            items.append((new_key, v))
    return dict(items)
