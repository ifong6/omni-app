"""
XLSX parser for the template pipeline.

Converts Excel files to structured data matching the LlamaParse output
format so downstream steps (classification, numbering detection, LLM
extraction) can work on the same dict shape regardless of source type.

Uses pandas + openpyxl + tabulate — same pattern as
feature/job_no_pattern_detector/services/job_list_parser.py
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

MAX_XLSX_ROWS = 500


def parse_xlsx_for_template(file_path: str) -> Dict[str, Any]:
    """Parse .xlsx and return structured data matching LlamaParse output format.

    Args:
        file_path: Path to the .xlsx file.

    Returns:
        Dict with keys:
            raw_text   – markdown table string (same role as LlamaParse raw_text)
            pages      – always 1 for xlsx
            metadata   – sheet-level info (sheet name, row/col counts)
            columns    – list of column header strings
            sample_rows – first N data rows as list-of-dicts (for JSX gen context)

    Raises:
        FileNotFoundError: If file does not exist.
        ValueError: If file is empty or exceeds row limit.
        ImportError: If pandas/openpyxl/tabulate are not installed.
    """
    try:
        import pandas as pd
    except ImportError:
        raise ImportError(
            "pandas is required for Excel parsing. "
            "Install with: pip install pandas openpyxl tabulate"
        )

    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    # Read first sheet, detect actual sheet name
    xl = pd.ExcelFile(file_path, engine="openpyxl")
    sheet_name = xl.sheet_names[0]

    if len(xl.sheet_names) > 1:
        logger.warning(
            "Excel file has %d sheets; only reading first sheet '%s'. "
            "Other sheets will be ignored.",
            len(xl.sheet_names), sheet_name,
        )

    df = pd.read_excel(xl, sheet_name=sheet_name)

    # Clean: drop fully empty rows/columns
    df = df.dropna(how="all").dropna(axis=1, how="all")

    if df.empty:
        raise ValueError(f"Excel file is empty or has no data: {path.name}")

    if len(df) > MAX_XLSX_ROWS:
        raise ValueError(
            f"Excel file has {len(df)} rows, max supported is {MAX_XLSX_ROWS}. "
            f"Please reduce the data and re-upload."
        )

    # Column headers
    columns: List[str] = [str(c) for c in df.columns.tolist()]

    # Sample rows (first 5) as list-of-dicts for LLM context
    sample_df = df.head(5).fillna("")
    sample_rows: List[Dict[str, Any]] = sample_df.to_dict(orient="records")
    # Keep numeric types for LLM context; stringify everything else
    for row in sample_rows:
        for k, v in row.items():
            if isinstance(v, (int, float)):
                continue
            row[k] = str(v) if v != "" else ""

    # Markdown table (full content for detection / numbering)
    markdown = df.to_markdown(index=False)
    if markdown is None:
        raise ValueError(f"Failed to convert Excel to markdown: {path.name}")

    logger.info(
        "Parsed xlsx: %s — %d rows, %d columns (sheet: %s)",
        path.name, len(df), len(columns), sheet_name,
    )

    return {
        "raw_text": markdown,
        "pages": 1,
        "metadata": {
            "source_type": "xlsx",
            "sheet_name": sheet_name,
            "row_count": len(df),
            "col_count": len(columns),
        },
        "columns": columns,
        "sample_rows": sample_rows,
    }
