"""
HTML module - HTML generation and manipulation.

This module provides:
- HTML skeleton generation from template fields
- HTML autofill with extracted data
- HTML sanitization
"""
from .generator import generate_html_skeleton
from .autofill import autofill_html, fill_html_skeleton

__all__ = [
    "generate_html_skeleton",
    "autofill_html",
    "fill_html_skeleton",
]
