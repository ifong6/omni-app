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
from .models import TemplateStructure
from ..transform.generator import generate_html_skeleton
from ..transform.gemini_generator import generate_html_from_pdf
from ..transform.autofill import autofill_html
from ..transform.strip_filled_data import strip_data_from_html
from ..transform.html_formatter import format_html

# *------------------------------------------------------* #
# *------- Configurations and Initializations -------* #
# *------------------------------------------------------* #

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
# - repo_root/.env.local) (common in monorepos)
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
_EXTRACTION_PROMPT = """
ROLE: Expert Data Extractor.
GOAL: accurate extraction of all data points in this Purchase Order.

INSTRUCTIONS:
1. Extract all visible fields (Order #, Date, Vendor Name, etc.).
2. For keys, use English snake_case.
3. For the main table, extract all line items exactly as they appear.
4. Do NOT generalize. Extract exactly what you see.
"""

_EXTRACT_CONFIG = ExtractConfig(
    use_reasoning=True,
    cite_sources=True,
    extraction_mode=ExtractMode.MULTIMODAL,
    invalidate_cache=True,
    system_prompt=_EXTRACTION_PROMPT,
)


# *--------------------------------------------------* #
# *------------------ Public API ------------------* #
# *--------------------------------------------------* #


def extract_template_structure(
    pdf_path: str | Path,
    doc_type: str = "quotation"
) -> Dict:
    """
    Extract template structure (headers/fields) from a PDF file.

    This extracts actual data then derives the template structure from it.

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
    extracted_data = _extract_with_llama(pdf_path)

    # Debug: log raw extraction output
    import json, logging
    logging.basicConfig(level=logging.DEBUG)
    _log = logging.getLogger("template_extractor")
    _log.info("=== RAW LLAMA EXTRACT OUTPUT ===")
    _log.info(json.dumps(extracted_data, indent=2, ensure_ascii=False, default=str))

    # Use doc_type detected by LlamaExtract from the PDF content,
    # fall back to the parameter if not detected
    detected_doc_type = extracted_data.get("doc_type") or doc_type

    # Derive template from extracted data
    fields = _derive_template_from_data(extracted_data)

    _log.info("=== DERIVED TEMPLATE FIELDS ===")
    _log.info(json.dumps(fields, indent=2, ensure_ascii=False, default=str))

    # PHASE 1: Generate a faithful HTML reproduction of the PDF.
    # This version of the HTML will contain all the original data from the PDF.
    try:
        _log.info("Generating faithful HTML from PDF via Gemini…")
        layout_html = generate_html_from_pdf(pdf_path)

        # PHASE 2: Format the raw HTML for readability and consistency.
        layout_html = format_html(layout_html)

        # PHASE 3: Strip all data from the now-formatted HTML to create a blank template.
        layout_html = strip_data_from_html(layout_html)

    except Exception as e:
        _log.warning("Gemini HTML generation failed, falling back to skeleton: %s", e)
        # Fallback to generic skeleton if Gemini fails
        field_map = {f.get("key", ""): f for f in fields}
        company_zh = _find_field_label(field_map, ["company_name_zh", "company_name", "公司名稱", "company"])
        company_en = _find_field_label(field_map, ["company_name_en", "company_english_name", "english_name"])
        company_loc = _find_field_label(field_map, ["company_location", "location", "company_address", "address"])
        layout_html = generate_html_skeleton(
            fields=fields,
            doc_type=detected_doc_type,
            template_name="",
            company_name_zh=company_zh,
            company_name_en=company_en,
            company_location=company_loc,
        )

    return {
        "doc_type": detected_doc_type,
        "fields": fields,
        "layout_html": layout_html,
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


# *---------------------------------------------------* #
# *----------------- Private Helpers -----------------* #
# *---------------------------------------------------* #


def _extract_with_llama(pdf_path: Path) -> Dict:
    """Extract template data using LlamaCloud."""
    # Validate API key at call time (not import time)
    api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
    if not api_key:
        raise RuntimeError(
            "LLAMA_CLOUD_API_KEY is not set. Add it to backend/.env or backend/.env.local "
            "or set it in your environment before calling template extraction."
        )

    global _llama_extract
    if _llama_extract is None:
        _llama_extract = LlamaExtract(api_key=api_key)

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
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        raise RuntimeError(f"LlamaCloud extraction failed: {str(e)}\\nDetails: {error_details}") from e
    
    # Convert to dict
    data = result.data
    if hasattr(data, "model_dump"):
        return data.model_dump()
    elif isinstance(data, dict):
        return data
    else:
        return dict(data) if hasattr(data, "__dict__") else {}


def _determine_type(value: str) -> str:
    """Determine field type from extracted value."""
    import re

    value_str = str(value).strip()

    if re.match(r'^\d{4}-\d{2}-\d{2}', value_str) or re.match(r'^\d{2}/\d{2}/\d{4}', value_str):
        return "date"

    if re.match(r'^[\\$\\£\\€\\¥]?\\s*\\d+[\\d,]*\\.?\\d*$', value_str) or '$' in value_str or '€' in value_str or '£' in value_str or '¥' in value_str:
        return "currency"

    if re.match(r'^\d+$', value_str):
        return "number"

    return "text"


def _derive_template_from_data(extracted_data: Dict) -> List[Dict]:
    """
    Derive template fields from extracted data by stripping values.

    Args:
        extracted_data: Dictionary with fields containing actual values

    Returns:
        List of template fields without values
    """
    template_fields = []

    for idx, data_field in enumerate(extracted_data.get("fields", [])):
        field_key = data_field.get("key", "")
        field_label = data_field.get("label", "")
        field_value = data_field.get("value", "")

        field_type = _determine_type(field_value)

        template_fields.append({
            "key": field_key,
            "label": field_label,
            "field_type": field_type,
            "order_index": idx,
            "section": None,
            "metadata": {},
        })

    table_headers = extracted_data.get("table_headers", [])
    if table_headers:
        columns = []
        for table_col in table_headers:
            columns.append({
                "key": table_col.get("semantic_key", ""),
                "label": table_col.get("header_text", ""),
                "type": "text"
            })

        template_fields.append({
            "key": "line_items",
            "label": "Line Items",
            "field_type": "table",
            "order_index": len(template_fields),
            "section": None,
            "metadata": {
                "columns": columns
            }
        })

    return template_fields


def _sanitize_key(key: str) -> str:
    """Ensures key is strict snake_case (lowercase, no spaces/special chars)."""
    import re
    # Replace non-alphanumeric with underscore, strip leading/trailing underscores
    clean = re.sub(r'[^a-z0-9]', '_', str(key).lower()).strip('_')
    return clean or "unknown_field"


def _find_field_label(field_map: Dict, candidate_keys: list) -> str:
    """Find a field label by trying multiple candidate keys."""
    for key in candidate_keys:
        if key in field_map:
            return field_map[key].get("label", "")
        # Also try case-insensitive
        for fk, fv in field_map.items():
            if fk.lower() == key.lower():
                return fv.get("label", "")
    return ""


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

    - Sanitizes keys to strict snake_case
    - Handles duplicate keys
    - Normalizes field_type to valid enum values
    - Moves source_header and required into metadata
    - Ensures table fields have proper columns metadata
    """
    normalized = []
    seen_keys = set()

    for idx, field in enumerate(raw_fields):
        # 1. Sanitize Key (ensure strict snake_case)
        raw_key = field.get("key", "")
        clean_key = _sanitize_key(raw_key)

        # 2. Handle Duplicates (e.g., two "Date" fields)
        if clean_key in seen_keys or not clean_key:
            clean_key = f"{clean_key or 'field'}_{idx}"
        seen_keys.add(clean_key)

        # 3. Type Normalization
        field_type = _normalize_field_type(field.get("field_type", "text"))

        # 4. Build metadata (handle None from LlamaExtract)
        metadata = field.get("metadata") or {}

        if field.get("source_header"):
            metadata["source_header"] = field["source_header"]
        if field.get("required"):
            metadata["required"] = field["required"]

        # 5. For table fields: sanitize column keys and use columns from LlamaExtract
        if field_type == "table":
            field_columns = field.get("columns")
            if field_columns and isinstance(field_columns, list) and len(field_columns) > 0:
                # Sanitize column keys as well
                sanitized_cols = []
                col_keys_seen = set()
                for col_idx, c in enumerate(field_columns):
                    col_key = _sanitize_key(c.get("key", ""))
                    if col_key in col_keys_seen or not col_key:
                        col_key = f"{col_key or 'col'}_{col_idx}"
                    col_keys_seen.add(col_key)
                    sanitized_cols.append({
                        "key": col_key,
                        "label": c.get("label", ""),
                        "type": c.get("type", "text")
                    })
                metadata["columns"] = sanitized_cols
            elif "columns" not in metadata:
                metadata["columns"] = DEFAULT_TABLE_COLUMNS.copy()

        normalized.append({
            "key": clean_key,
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
