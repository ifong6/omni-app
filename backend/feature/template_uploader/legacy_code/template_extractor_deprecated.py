"""
Template Extractor - DEPRECATED

This module is deprecated. Use feature.template_uploader.extraction.template_extractor instead.

This file re-exports from the new module for backward compatibility only.
"""
import warnings

warnings.warn(
    "feature.template_uploader.template_extractor is deprecated. "
    "Use feature.template_uploader.extraction.template_extractor instead.",
    DeprecationWarning,
    stacklevel=2
)

# Re-export from new locations
from feature.template_uploader.extraction.template_extractor import (
    extract_template_structure,
    match_template_to_structure,
    autofill_template,
)

from feature.template_uploader.extraction.models import (
    TemplateField,
    TemplateStructure,
)

from feature.template_uploader.legacy_code.generator import generate_html_skeleton

from core.constants import VALID_FIELD_TYPES

__all__ = [
    "extract_template_structure",
    "match_template_to_structure",
    "autofill_template",
    "generate_html_skeleton",
    "TemplateField",
    "TemplateStructure",
    "VALID_FIELD_TYPES",
]
