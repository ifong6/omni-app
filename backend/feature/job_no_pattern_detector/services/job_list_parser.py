"""Job list parser - converts Excel/PDF/image files to markdown tables.

This service handles parsing of job list files in various formats:
- Excel (.xlsx) - Direct pandas conversion
- PDF (.pdf) - LlamaParse cloud extraction
- Images (.jpg, .png) - LlamaParse cloud OCR extraction

Uses llama-parse SDK (LlamaParse) for PDF and image parsing.
Only extracts markdown content -- does NOT use template creation logic.
"""

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# Supported image extensions for OCR path
_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}


def _get_llama_parser():
    """
    Create a LlamaParse client configured for markdown extraction.

    Raises:
        RuntimeError: If SDK is not installed or API key is missing.
    """
    try:
        from llama_parse import LlamaParse, ResultType
    except ImportError:
        raise RuntimeError(
            "llama-parse is required for PDF/image parsing. "
            "Install with: pip install llama-parse"
        )

    api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
    if not api_key:
        raise RuntimeError(
            "LLAMA_CLOUD_API_KEY environment variable must be set "
            "for PDF/image parsing."
        )

    return LlamaParse(
        api_key=api_key,
        result_type=ResultType.MD,
        verbose=False,
    )


async def _extract_markdown_via_llama(file_path: str) -> str:
    """
    Extract markdown from a file (PDF or image) using LlamaParse.

    Uses the async aload_data() method to avoid nested event loop issues.

    Args:
        file_path: Absolute path to the file.

    Returns:
        Extracted markdown string.

    Raises:
        RuntimeError: If SDK/API key is missing or parsing fails.
        ValueError: If no content could be extracted.
    """
    parser = _get_llama_parser()

    # Use async aload_data() method to avoid nested event loop issues
    documents = await parser.aload_data(file_path)

    # Aggregate content from all documents/pages
    markdown = "\n\n".join([doc.text for doc in documents])

    if not markdown or not markdown.strip():
        raise ValueError(
            f"No content could be extracted from file: {Path(file_path).name}"
        )

    logger.info(
        "Extracted %d characters of markdown from %s",
        len(markdown),
        Path(file_path).name,
    )
    return markdown


async def parse_job_list(file_path: str) -> str:
    """
    Parse job list file to markdown table format.

    Args:
        file_path: Absolute path to the uploaded file

    Returns:
        Markdown-formatted table string

    Raises:
        ValueError: If file format is unsupported
        FileNotFoundError: If file doesn't exist
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    suffix = path.suffix.lower()

    if suffix == '.xlsx':
        logger.info("[STEP 2] Parsing Excel file via pandas: %s", path.name)
        return parse_excel_to_markdown(file_path)
    elif suffix == '.pdf':
        logger.info("[STEP 2] Parsing PDF file via LlamaParse (cloud OCR): %s", path.name)
        return await parse_pdf_with_llama(file_path)
    elif suffix in _IMAGE_EXTENSIONS:
        logger.info("[STEP 2] Parsing image file via LlamaParse (cloud OCR): %s", path.name)
        return await ocr_image_to_markdown(file_path)
    else:
        raise ValueError(
            f"Unsupported file format: {suffix}. "
            "Supported formats: .xlsx, .pdf, .jpg, .jpeg, .png"
        )


def parse_excel_to_markdown(file_path: str) -> str:
    """
    Convert Excel spreadsheet to markdown table.

    Args:
        file_path: Path to .xlsx file

    Returns:
        Markdown table string

    Raises:
        ImportError: If pandas is not installed
        Exception: If Excel file is malformed or unreadable
    """
    try:
        import pandas as pd
    except ImportError:
        raise ImportError(
            "pandas is required for Excel parsing. "
            "Install with: pip install pandas openpyxl"
        )

    try:
        # Read Excel file (first sheet by default)
        df = pd.read_excel(file_path, engine='openpyxl')

        # Clean up: remove completely empty rows/columns
        df = df.dropna(how='all').dropna(axis=1, how='all')

        # Convert to markdown
        markdown = df.to_markdown(index=False)

        if markdown is None:
            raise ValueError("Failed to convert Excel to markdown: empty result")

        logger.debug(f"Parsed {len(df)} rows from Excel")
        return markdown

    except Exception as e:
        logger.error(f"Failed to parse Excel file: {e}")
        raise ValueError(f"Failed to parse Excel file: {str(e)}") from e


async def parse_pdf_with_llama(file_path: str) -> str:
    """
    Parse PDF file to markdown using LlamaParse cloud service.

    Args:
        file_path: Path to .pdf file

    Returns:
        Markdown string extracted from the PDF.

    Raises:
        RuntimeError: If LlamaParse SDK or API key is not available.
        ValueError: If no content could be extracted.
    """
    return await _extract_markdown_via_llama(file_path)


async def ocr_image_to_markdown(file_path: str) -> str:
    """
    Parse image file to markdown using LlamaParse cloud OCR.

    LlamaParse handles OCR natively for image files (.jpg, .jpeg, .png),
    extracting text and table structures into markdown format.

    Args:
        file_path: Path to image file (.jpg, .jpeg, .png)

    Returns:
        Markdown string extracted via OCR.

    Raises:
        RuntimeError: If LlamaParse SDK or API key is not available.
        ValueError: If no content could be extracted.
    """
    return await _extract_markdown_via_llama(file_path)
