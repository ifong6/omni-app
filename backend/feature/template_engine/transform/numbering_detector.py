"""
NumberingDetector — classify and decompose document-number fields.

Runs during the Transform phase of the template ETL pipeline.
Input:  list of FormField (extracted from PDF)
Output: dict mapping field_key -> NumberingRule for detected number fields.

Detection is heuristic (regex on key/label + positional token analysis).
No additional LLM call is needed.
"""
from __future__ import annotations

import enum
import logging
import re
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from feature.template_engine.models.template_models import FormField

logger = logging.getLogger(__name__)


# ── Models (self-contained) ────────────────────────────────────────


class SegmentRole(str, enum.Enum):
    PREFIX = "prefix"
    YEAR = "year"
    SEQUENCE = "sequence"
    JOB_REF = "job_ref"
    REVISION = "revision"
    CUSTOM = "custom"


class NumberSegment(BaseModel):
    role: SegmentRole
    value: str = ""
    padding: int = 0
    separator_after: str = ""


class NumberingRule(BaseModel):
    segments: List[NumberSegment] = Field(default_factory=list)
    example_value: str = ""
    doc_number_type: str = ""
    enable_revision: bool = False
    format_pattern: str = ""

    def to_format_string(self) -> str:
        """Build a human-readable format pattern from segments."""
        parts: List[str] = []
        for seg in self.segments:
            if seg.role == SegmentRole.PREFIX:
                parts.append(seg.value)
            elif seg.role == SegmentRole.YEAR:
                parts.append("{year}")
            elif seg.role == SegmentRole.SEQUENCE:
                label = f"{{sequence:{seg.padding}d}}" if seg.padding else "{sequence}"
                # Only prepend value if it's a non-numeric literal prefix (e.g. "No")
                if seg.value and not seg.value.strip().isdigit():
                    parts.append(seg.value + label)
                else:
                    parts.append(label)
            elif seg.role == SegmentRole.JOB_REF:
                parts.append("{job_ref}")
            elif seg.role == SegmentRole.REVISION:
                label = f"{{revision:{seg.padding}d}}" if seg.padding else "{revision}"
                # Only prepend value if it's a non-numeric literal prefix (e.g. "R", "V")
                if seg.value and not seg.value.strip().isdigit():
                    parts.append(seg.value + label)
                else:
                    parts.append(label)
            else:
                parts.append(seg.value or "{custom}")
            if seg.separator_after:
                parts.append(seg.separator_after)
        return "".join(parts)


# ── Step 1: Classify which fields are document numbers ──────────────

_DOC_NUMBER_PATTERNS: Dict[str, re.Pattern] = {  # type: ignore[type-arg]
    "quotation_number": re.compile(
        r"quotation.?n(?:o|umber|um)|quo.?no|"
        r"報價編號|报价编号|報價單號|报价单号",
        re.IGNORECASE,
    ),
    "invoice_number": re.compile(
        r"invoice.?n(?:o|umber|um)|inv.?no|"
        r"發票號碼|发票号码|發票編號|发票编号",
        re.IGNORECASE,
    ),
    "po_number": re.compile(
        r"p\.?o\.?.?n(?:o|umber|um)|purchase.?order.?n(?:o|umber)|order.?n(?:o|umber)|"
        r"訂單號|订单号|採購單號|采购单号|訂購單號",
        re.IGNORECASE,
    ),
    "receipt_number": re.compile(
        r"receipt.?n(?:o|umber|um)|"
        r"收據編號|收据编号|收據號碼|收据号码",
        re.IGNORECASE,
    ),
    "reference_number": re.compile(
        r"ref(?:erence)?.?n(?:o|umber|um)|"
        r"參考編號|参考编号",
        re.IGNORECASE,
    ),
}


def _classify_field(field: FormField) -> Optional[str]:
    """Return the doc_number_type if the field looks like a document number."""
    text = f"{field.key} {field.label}"
    for number_type, pattern in _DOC_NUMBER_PATTERNS.items():
        if pattern.search(text):
            return number_type
    return None


# ── Step 2: Decompose a sample value into segments ──────────────────

_SEP_RE = re.compile(r"([-/.])")
_YEAR4_RE = re.compile(r"^(20\d{2})$")
_KNOWN_PREFIXES = {
    "Q", "INV", "PO", "RC", "REC", "REF", "SO", "DO", "CN", "DN",
}


def _decompose_value(value: str) -> List[NumberSegment]:
    """
    Split a sample document number into NumberSegment objects.

    Uses positional weighting:
    - Position 0: alpha tokens are likely PREFIX
    - Subsequent: 4-digit 20xx=YEAR, alpha+digit mix=JOB_REF
    - ``q`` + digits = SEQUENCE, ``R/r`` + digits = REVISION
    - Trailing pure digits = SEQUENCE
    - No-delimiter fallback: values >6 chars with no separators -> CUSTOM
    """
    if not value or not value.strip():
        return []

    value = value.strip()

    # No-delimiter fallback: Only for pure alphabetic or very complex patterns
    # Don't use this fallback if the value has a clear alpha prefix + digits pattern
    has_alpha = any(c.isalpha() for c in value)
    has_digit = any(c.isdigit() for c in value)
    if not _SEP_RE.search(value) and len(value) > 6:
        # Allow mixed alpha-digit to be split normally
        if not (has_alpha and has_digit):
            return [NumberSegment(role=SegmentRole.CUSTOM, value=value, padding=0)]

    # Split while keeping separators
    raw_tokens = _SEP_RE.split(value)
    segments: List[NumberSegment] = []

    i = 0
    while i < len(raw_tokens):
        token = raw_tokens[i].strip()
        separator = ""

        # Look ahead for separator
        if i + 1 < len(raw_tokens) and _SEP_RE.fullmatch(raw_tokens[i + 1]):
            separator = raw_tokens[i + 1]
            i += 2
        else:
            i += 1

        if not token:
            continue

        position = len(segments)

        # Special handling for first token with mixed alpha+digit (e.g., "Q001", "QUOT2024")
        # Split into PREFIX (alpha) + digit segments to preserve character prefix as literal
        if position == 0 and len(token) > 1:
            # Find where digits start
            alpha_prefix = ""
            digit_start = -1
            for idx, char in enumerate(token):
                if char.isdigit():
                    digit_start = idx
                    break
                if char.isalpha():
                    alpha_prefix += char

            # If we have both alpha prefix and digits, split them
            if alpha_prefix and digit_start >= 0:
                digit_part = token[digit_start:]

                # Add PREFIX segment for alpha part
                prefix_seg = NumberSegment(
                    role=SegmentRole.PREFIX,
                    value=alpha_prefix,
                    padding=0,
                    separator_after=""
                )
                segments.append(prefix_seg)

                # Classify the digit part as a new token at position 1
                digit_seg = _classify_token(digit_part, position=1)
                digit_seg.separator_after = separator
                segments.append(digit_seg)
                continue

        # Standard classification
        segment = _classify_token(token, position)
        segment.separator_after = separator
        segments.append(segment)

    return segments


def _classify_token(token: str, position: int) -> NumberSegment:
    """Classify a single token into a NumberSegment using positional weighting."""
    upper = token.upper()
    is_first = position == 0

    # Known prefix letters (Q, INV, PO, ...) — only at first position
    if is_first and upper in _KNOWN_PREFIXES:
        return NumberSegment(role=SegmentRole.PREFIX, value=token, padding=0)

    # First position: pure alpha -> PREFIX
    if is_first and token.isalpha():
        return NumberSegment(role=SegmentRole.PREFIX, value=token, padding=0)

    # 4-digit year
    if _YEAR4_RE.match(token):
        return NumberSegment(role=SegmentRole.YEAR, padding=4)

    # Token starting with known role letters: "q1" -> SEQUENCE, "R01" -> REVISION
    if len(token) >= 2:
        letter, rest = token[0], token[1:]
        if letter.lower() == "r" and rest.isdigit():
            return NumberSegment(
                role=SegmentRole.REVISION,
                value=letter,
                padding=len(rest),
            )
        if letter.lower() == "q" and rest.isdigit():
            return NumberSegment(
                role=SegmentRole.SEQUENCE,
                value=letter,
                padding=len(rest),
            )

    # Pure digits
    if token.isdigit():
        width = len(token)
        # 2-digit in range 20-30 near the start (positions 1-3) -> likely YEAR
        if width == 2 and position <= 3 and 20 <= int(token) <= 30:
            return NumberSegment(role=SegmentRole.YEAR, padding=2)
        return NumberSegment(role=SegmentRole.SEQUENCE, padding=width)

    # Alphanumeric mix (e.g., "JCP") -> JOB_REF
    if any(c.isdigit() for c in token) and any(c.isalpha() for c in token):
        return NumberSegment(role=SegmentRole.JOB_REF, padding=0)

    # Non-first alpha tokens (e.g., "JCP" as a company code) -> JOB_REF
    if token.isalpha() and not is_first:
        return NumberSegment(role=SegmentRole.JOB_REF, padding=0)

    return NumberSegment(role=SegmentRole.CUSTOM, value=token, padding=0)


# ── Public API ──────────────────────────────────────────────────────

def detect_numbering_rules(
    fields: List[FormField],
    doc_type: str,
) -> Dict[str, NumberingRule]:
    """
    Scan extracted fields for document-number fields and decompose
    their sample values into NumberingRule objects.

    Returns:
        Mapping of field_key -> NumberingRule for each detected number field.
    """
    results: Dict[str, NumberingRule] = {}

    for field in fields:
        number_type = _classify_field(field)
        if number_type is None:
            continue

        segments = _decompose_value(field.value)

        # Detect if any segment is a revision
        has_revision = any(s.role == SegmentRole.REVISION for s in segments)

        rule = NumberingRule(
            segments=segments,
            example_value=field.value if field.value else "",
            doc_number_type=number_type,
            enable_revision=has_revision,
        )
        # Derive format_pattern
        rule.format_pattern = rule.to_format_string()

        results[field.key] = rule
        logger.info(
            "Detected numbering rule for field '%s' (%s): %s",
            field.key,
            number_type,
            rule.format_pattern or "(no segments)",
        )

    return results
