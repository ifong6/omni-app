"""
Template structure extraction - re-export from implementation in services.core.

The implementation lives in feature.template_uploader.services.core.template_extractor
so that extraction remains the public API for callers (template_service, legacy_code).
"""
from feature.template_uploader.services.core.template_extractor import (
    extract_template_structure,
    match_template_to_structure,
    autofill_template,
)

__all__ = [
    "extract_template_structure",
    "match_template_to_structure",
    "autofill_template",
]
