"""
Shared module - cross-feature constants, enums, and utilities.

This module contains code that is genuinely shared across multiple features
(e.g., database enum values). Feature-specific logic belongs in feature/.
"""
from .constants import (
    VALID_DOMAINS,
    VALID_DOC_TYPES,
    VALID_FIELD_TYPES,
    SECTION_ORDER,
    DOC_TYPE_TITLES,
)

__all__ = [
    "VALID_DOMAINS",
    "VALID_DOC_TYPES",
    "VALID_FIELD_TYPES",
    "SECTION_ORDER",
    "DOC_TYPE_TITLES",
]
