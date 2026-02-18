"""
Template Extractor

Extracts template structure (headers/fields) from PDFs without storing actual values.
Used to build reusable form templates.

This module orchestrates:
- PDF extraction via LlamaExtract
- Field normalization
- HTML skeleton generation
- Template matching and autofill
"""
import os
from pathlib import Path
from typing import Dict, List, Optional

from dotenv import load_dotenv
from llama_cloud_services import LlamaExtract
from llama_cloud import ExtractConfig, ExtractMode

from core.constants import (
    VALID_FIELD_TYPES,
    FIELD_TYPE_MAPPINGS,
    DEFAULT_TABLE_COLUMNS,
)
from core.extraction.models import TemplateField, TemplateStructure
from core.html.generator import generate_html_skeleton
from core.html.autofill import autofill_html

# Handle event loop issues in Flask's synchronous context
try:
    import nest_asyncio
    nest_asyncio.apply()
    _NEST_ASYNCIO_AVAILABLE = True
except ImportError:
    _NEST_ASYNCIO_AVAILABLE = False

# Load environment variables (do not hard-fail at import time)
# This allows the server to boot even if extraction features are not used.
#
# We support both locations:
# - backend/.env(.local)  (preferred for backend-only settings)
# - repo_root/.env(.local) (common in monorepos)
_backend_dir = Path(__file__).parent.parent.parent
_repo_root = _backend_dir.parent

# Load from repo root first (lowest precedence)
load_dotenv(dotenv_path=_repo_root / ".env", override=False)
load_dotenv(dotenv_path=_repo_root / ".env.local", override=False)

# Load from backend folder second (higher precedence)
load_dotenv(dotenv_path=_backend_dir / ".env", override=False)
load_dotenv(dotenv_path=_backend_dir / ".env.local", override=True)

# Initialize LlamaExtract client lazily (only when extraction is called)
_llama_extract = None

# Extraction configuration
_EXTRACTION_PROMPT = """Extract ONLY the structure and headers from this document. 
Do NOT extract actual values or data.
Identify:
- Field names/headers (e.g., "Customer Name", "Date", "Total")
- Field types (text, number, date, currency, etc.)
- Field groupings/sections (Header, Customer Info, Line Items, Totals, etc.)
- Field order/position
- Whether fields are required

Return the structure as a list of fields with their properties, but NO actual values."""

_EXTRACT_CONFIG = ExtractConfig(
    use_reasoning=True,
    cite_sources=True,
    extraction_mode=ExtractMode.MULTIMODAL,
    invalidate_cache=True,
    system_prompt=_EXTRACTION_PROMPT,
)


# =============================================================================
# Public API
# =============================================================================

def extract_template_structure(
    pdf_path: str | Path,
    doc_type: str = "quotation"
) -> Dict:
    """
    Extract template structure (headers/fields) from a PDF file.
    
    This extracts ONLY the structure, not actual values.
    
    Args:
        pdf_path: Path to the PDF file
        doc_type: Document type (quotation, invoice, receipt, etc.)
    
    Returns:
        Dictionary containing template structure:
        {
            'doc_type': 'quotation',
            'fields': [...],
            'layout_html': '...',
            'metadata': {...}
        }
    
    Raises:
        FileNotFoundError: If PDF file doesn't exist
        RuntimeError: If extraction fails
    """
    pdf_path = Path(pdf_path)
    
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found at {pdf_path}")
    
    # Extract using LlamaCloud
    template_data = _extract_with_llama(pdf_path)
    
    # Normalize fields
    raw_fields = template_data.get("fields", [])
    fields = _normalize_fields(raw_fields)
    
    # Generate HTML skeleton
    html_skeleton = generate_html_skeleton(
        fields=fields,
        doc_type=doc_type,
        template_name=""
    )
    
    return {
        "doc_type": doc_type,
        "fields": fields,
        "layout_html": html_skeleton,
        "metadata": {
            "page_count": None,
            "extracted_at": None,
        }
    }


def match_template_to_structure(
    pdf_structure: Dict,
    existing_templates: List[Dict]
) -> Optional[Dict]:
    """
    Match a PDF structure to an existing template.
    
    Uses field key matching to find the best match.
    Requires at least 50% field overlap.
    
    Args:
        pdf_structure: Structure extracted from PDF
        existing_templates: List of existing templates to match against
    
    Returns:
        Best matching template or None if no good match found
    """
    if not existing_templates:
        return None
    
    pdf_field_keys = {
        f.get("key", "") for f in pdf_structure.get("fields", [])
    }
    
    best_match = None
    best_score = 0.0
    
    for template in existing_templates:
        template_field_keys = {
            f.get("key", "") for f in template.get("fields", [])
        }
        
        # Calculate overlap score
        matching_keys = pdf_field_keys.intersection(template_field_keys)
        total_keys = max(len(pdf_field_keys), len(template_field_keys), 1)
        score = len(matching_keys) / total_keys
        
        if score > best_score and score >= 0.5:
            best_score = score
            best_match = template
    
    return best_match


def autofill_template(template: Dict, extracted_data: Dict) -> Dict:
    """
    Auto-fill a template with extracted data.
    
    Maps extracted data fields to template fields by key and
    fills the HTML skeleton with values.
    
    Args:
        template: Template structure with fields and layout_html
        extracted_data: Extracted data from PDF
    
    Returns:
        Filled template with values
    """
    return autofill_html(template, extracted_data)


# =============================================================================
# Private Helpers
# =============================================================================

def _extract_with_llama(pdf_path: Path) -> Dict:
    """Extract template data using LlamaCloud."""
    # Validate API key at call time (not import time)
    if "LLAMA_CLOUD_API_KEY" not in os.environ:
        raise RuntimeError(
            "LLAMA_CLOUD_API_KEY is not set. Add it to backend/.env or backend/.env.local "
            "or set it in your environment before calling template extraction."
        )

    global _llama_extract
    if _llama_extract is None:
        _llama_extract = LlamaExtract()

    try:
        result = _llama_extract.extract(
            files=[str(pdf_path)],
            data_schema=TemplateStructure,
            config=_EXTRACT_CONFIG,
        )
    except RuntimeError as e:
        if "event loop" in str(e).lower():
            if not _NEST_ASYNCIO_AVAILABLE:
                raise RuntimeError(
                    "Event loop error. Install nest_asyncio: pip install nest_asyncio"
                ) from e
            # Retry with nest_asyncio applied
            result = _llama_extract.extract(
                files=[str(pdf_path)],
                data_schema=TemplateStructure,
                config=_EXTRACT_CONFIG,
            )
        else:
            raise
    
    # Convert to dict
    data = result.data
    if hasattr(data, "model_dump"):
        return data.model_dump()
    elif isinstance(data, dict):
        return data
    else:
        return dict(data) if hasattr(data, "__dict__") else {}


def _normalize_field_type(field_type: str) -> str:
    """Normalize field type to valid database enum value."""
    field_type = field_type.lower()
    normalized = FIELD_TYPE_MAPPINGS.get(field_type, field_type)
    
    if normalized not in VALID_FIELD_TYPES:
        return "text"
    
    return normalized


def _normalize_fields(raw_fields: List[Dict]) -> List[Dict]:
    """
    Normalize extracted fields to match database schema.
    
    - Normalizes field_type to valid enum values
    - Moves source_header and required into metadata
    - Ensures table fields have proper columns metadata
    """
    normalized = []
    
    for idx, field in enumerate(raw_fields):
        field_type = _normalize_field_type(field.get("field_type", "text"))
        
        # Build metadata
        metadata = field.get("metadata", {})
        
        if field.get("source_header"):
            metadata["source_header"] = field["source_header"]
        if field.get("required"):
            metadata["required"] = field["required"]
        
        # Ensure table fields have columns
        if field_type == "table" and "columns" not in metadata:
            metadata["columns"] = DEFAULT_TABLE_COLUMNS.copy()
        
        normalized.append({
            "key": field.get("key", f"field_{idx}"),
            "label": field.get("label", field.get("key", f"Field {idx}")),
            "field_type": field_type,
            "order_index": field.get("order_index", idx),
            "section": field.get("section"),
            "metadata": metadata,
            # Legacy fields for backward compatibility
            "source_header": field.get("source_header"),
            "required": field.get("required", False),
        })
    
    return normalized
