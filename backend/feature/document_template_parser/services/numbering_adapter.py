"""
Numbering Detection Adapter — bridges V3 pipeline raw text with
the numbering detector's FormField-based interface.

Extracts document-number label+value pairs (e.g. "Quotation No.: Q-JCP-25-43")
from raw LlamaParse markdown and feeds them through the numbering detector.
"""

import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Patterns to extract document-number label+value pairs ────────────────
# Each entry: (compiled_regex, canonical_field_key)
# Regex captures: group(1)=label_text, group(2)=value_text

_RAW_TEXT_NUMBER_PATTERNS: List[tuple] = [
    # English patterns
    (
        re.compile(
            r"(quotation\s*n(?:o|umber|um)\.?|quo\.?\s*no\.?)"
            r"\s*[:：︰]\s*(.+)",
            re.IGNORECASE,
        ),
        "quotation_number",
    ),
    (
        re.compile(
            r"(invoice\s*n(?:o|umber|um)\.?|inv\.?\s*no\.?)"
            r"\s*[:：︰]\s*(.+)",
            re.IGNORECASE,
        ),
        "invoice_number",
    ),
    (
        re.compile(
            r"(p\.?o\.?\s*n(?:o|umber|um)\.?|purchase\s*order\s*n(?:o|umber)\.?|order\s*n(?:o|umber)\.?)"
            r"\s*[:：︰]\s*(.+)",
            re.IGNORECASE,
        ),
        "po_number",
    ),
    (
        re.compile(
            r"(receipt\s*n(?:o|umber|um)\.?)"
            r"\s*[:：︰]\s*(.+)",
            re.IGNORECASE,
        ),
        "receipt_number",
    ),
    (
        re.compile(
            r"(ref(?:erence)?\s*n(?:o|umber|um)\.?)"
            r"\s*[:：︰]\s*(.+)",
            re.IGNORECASE,
        ),
        "reference_number",
    ),
    # Chinese patterns
    (
        re.compile(r"(報價編號|报价编号|報價單號|报价单号)\s*[:：︰]\s*(.+)"),
        "quotation_number",
    ),
    (
        re.compile(r"(發票號碼|发票号码|發票編號|发票编号)\s*[:：︰]\s*(.+)"),
        "invoice_number",
    ),
    (
        re.compile(r"(訂單號|订单号|採購單號|采购单号|訂購單號)\s*[:：︰]\s*(.+)"),
        "po_number",
    ),
    (
        re.compile(r"(收據編號|收据编号|收據號碼|收据号码)\s*[:：︰]\s*(.+)"),
        "receipt_number",
    ),
    (
        re.compile(r"(參考編號|参考编号)\s*[:：︰]\s*(.+)"),
        "reference_number",
    ),
    # Generic "編號" catch-all — must be LAST so specific patterns take priority
    (
        re.compile(r"(編號|编号)\s*[:：︰]\s*(.+)"),
        "quotation_number",
    ),
]


def _extract_number_fields_from_raw_text(raw_text: str) -> List:
    """
    Extract document-number fields from raw LlamaParse markdown text.

    Scans each line for known document-number label patterns and extracts
    the adjacent value. Returns FormField-compatible objects for the
    numbering detector.
    """
    from feature.template_engine.models.template_models import FormField

    fields: List[FormField] = []
    seen_keys: set = set()

    for line in raw_text.splitlines():
        line = line.strip()
        if not line:
            continue

        for pattern, field_key in _RAW_TEXT_NUMBER_PATTERNS:
            match = pattern.search(line)
            if match and field_key not in seen_keys:
                label_text = match.group(1).strip()
                value_text = match.group(2).strip()

                # Clean up common markdown artifacts
                value_text = value_text.strip("|").strip()
                if not value_text or value_text in ("N/A", "-", "—", ""):
                    continue

                logger.info(
                    "Numbering field matched: %s='%s' (label='%s', raw_line='%s')",
                    field_key, value_text, label_text, line[:120],
                )
                fields.append(FormField(
                    key=field_key,
                    label=label_text,
                    value=value_text,
                    field_type="text",
                ))
                seen_keys.add(field_key)
                break  # One match per line

    return fields


def detect_numbering_from_parsed_data(
    parsed_data: dict,
    doc_type: str,
) -> Optional[Dict[str, Any]]:
    """
    Run numbering detection on raw parsed data.

    Returns serialized rules dict (field_key → dict with "format_pattern"),
    or None if no numbering patterns are detected.
    """
    from feature.template_engine.transform.numbering_detector import detect_numbering_rules

    if not parsed_data:
        return None

    raw_text = parsed_data.get("raw_text", "")
    if not raw_text:
        return None

    fields = _extract_number_fields_from_raw_text(raw_text)
    if not fields:
        logger.debug("No document-number fields found in raw text")
        return None

    logger.info("Numbering detection: found %d candidate fields", len(fields))
    for f in fields:
        sample = f.value if hasattr(f, "value") else (f.sample_values[0] if getattr(f, "sample_values", None) else "")
        logger.info("  - %s: '%s'", f.key, sample)

    rules = detect_numbering_rules(fields, doc_type)
    if not rules:
        logger.debug("Numbering detector found no patterns")
        return None

    serialized = {key: rule.model_dump() for key, rule in rules.items()}

    logger.info(
        "Detected numbering rules: %s",
        {k: v.get("format_pattern", "") for k, v in serialized.items()},
    )
    return serialized
