"""
Tool: call_llamaparse
Re-extracts data from a specific region when values seem wrong.
Used by the refine node when Gemini diagnoses blame = "llamaparse_data".
"""
from typing import Dict, Any
from ...services.llamaparse.client import LlamaParseClient


async def call_llamaparse(
    pdf_path: str,
    region_bbox: Dict[str, Any] = None,
) -> Dict[str, Any]:
    """
    Re-extract structured data from the PDF.
    Currently re-parses the full document (region-specific extraction
    would require additional LlamaParse API features).
    Returns structured data dict.
    """
    client = LlamaParseClient()
    result = await client.parse_pdf(pdf_path)

    # If region_bbox is provided, we could filter results in future.
    # For now, return the full re-parsed data.
    if region_bbox:
        result["re_extract_region"] = region_bbox

    return result
