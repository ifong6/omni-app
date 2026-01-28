"""
Core module - shared utilities, models, and business logic.

This module contains:
- constants: Shared enums and configuration values
- extraction: PDF data and template extraction
- html: HTML generation and manipulation
"""
from .constants import (
    VALID_DOMAINS,
    VALID_SERVICE_LINES,
    VALID_DOC_TYPES,
    VALID_FIELD_TYPES,
    SECTION_ORDER,
    DOC_TYPE_TITLES,
)

__all__ = [
    "VALID_DOMAINS",
    "VALID_SERVICE_LINES",
    "VALID_DOC_TYPES",
    "VALID_FIELD_TYPES",
    "SECTION_ORDER",
    "DOC_TYPE_TITLES",
]
