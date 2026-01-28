"""
Quotation Extractor (Core Wrapper)

This module provides a stable import path:
`from core.extraction.quote_extractor import extract_quotation`

The actual implementation currently lives in `feature.template_uploader.quote`.
We import it lazily so the API server can boot even if optional dependencies
or environment variables (e.g. LLAMA_CLOUD_API_KEY) are not configured yet.
"""

from pathlib import Path
from typing import Dict, Union


def extract_quotation(pdf_path: Union[str, Path]) -> Dict:
    """
    Extract structured quotation data from a PDF file.

    Args:
        pdf_path: Path to the PDF file

    Returns:
        Dict with keys:
        - data: extracted structured data
        - html: optional rendered HTML (if available)
    """
    # Lazy import to avoid import-time failures
    from feature.template_uploader.quote import extract_quotation as _impl

    return _impl(pdf_path)


