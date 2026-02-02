"""
Extraction module - PDF data extraction and template structure parsing.

This module provides:
- Template structure extraction from PDFs
- Quotation data extraction from PDFs
- Template matching and autofill capabilities
"""
from .models import TemplateField, TemplateStructure
from .template_extractor import (
    extract_template_structure,
    match_template_to_structure,
    autofill_template,
)

__all__ = [
    # Models
    "TemplateField",
    "TemplateStructure",
    # Functions
    "extract_template_structure",
    "match_template_to_structure",
    "autofill_template",
]
