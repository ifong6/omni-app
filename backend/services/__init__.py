"""
Services module - Business logic layer.

This module provides use cases for:
- Template extraction and management
- Quotation processing
"""
from .template_service import (
    extract_template_usecase,
    list_templates_usecase,
    get_template_usecase,
    delete_template_usecase,
    autofill_usecase,
)

__all__ = [
    "extract_template_usecase",
    "list_templates_usecase",
    "get_template_usecase",
    "delete_template_usecase",
    "autofill_usecase",
]
