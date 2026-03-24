"""
Auto-generate personalized template names from extracted document fields.

Used in Stage 1 of the two-stage template creation pipeline to suggest
human-friendly names like "CHUNPAK Quotation" instead of generic names.
"""
import re
from typing import List, Optional

from feature.template_engine.models.template_models import FormField


def infer_template_name(fields: List[FormField], doc_type: str) -> str:
    """
    Auto-generate a personalized template name from extracted fields.

    Args:
        fields: List of extracted form fields from the document
        doc_type: Document type (quotation, invoice, purchase, receipt)

    Returns:
        Personalized template name (e.g., "CHUNPAK Quotation")
        or generic fallback (e.g., "Template Quotation")

    Examples:
        >>> fields = [FormField(key="company_name", value="CHUNPAK ENGINEERING LIMITED", ...)]
        >>> infer_template_name(fields, "quotation")
        "CHUNPAK Quotation"
    """
    # Priority order: look for company/vendor/business name fields
    name_candidates = [
        "company_name",
        "vendor_name",
        "business_name",
        "supplier_name",
        "seller_name",
        "issued_by",
        "from_company",
        "from",
        "seller",
    ]

    company_name = None

    # First pass: exact key match
    for field in fields:
        if field.key.lower() in name_candidates and field.value:
            company_name = field.value.strip()
            break

    # Second pass: fuzzy match if exact key not found
    if not company_name:
        fuzzy_keywords = ["company", "vendor", "business", "supplier", "seller"]
        for field in fields:
            if field.value and any(kw in field.key.lower() for kw in fuzzy_keywords):
                company_name = field.value.strip()
                break

    # Format doc_type nicely
    doc_type_display = {
        "quotation": "Quotation",
        "invoice": "Invoice",
        "purchase": "Purchase Order",
        "receipt": "Receipt",
        "contract": "Contract",
    }.get(doc_type, doc_type.title())

    if company_name:
        # Clean up company name (remove common suffixes and extra whitespace)
        clean_name = _clean_company_name(company_name)
        return f"{clean_name} {doc_type_display}"
    else:
        # Fallback: generic name with doc type
        return f"Template {doc_type_display}"


def _clean_company_name(name: str) -> str:
    """
    Clean up company name by removing common legal suffixes and formatting.

    Examples:
        "CHUNPAK ENGINEERING LIMITED" → "CHUNPAK"
        "ABC Company Ltd." → "ABC Company"
        "XYZ Corp." → "XYZ"
    """
    # Remove common legal entity suffixes (case-insensitive)
    suffixes_pattern = r'\s+(Ltd\.?|Limited|Inc\.?|Incorporated|Corp\.?|Corporation|Company|Co\.?|LLC|LLP|PLC|Pty\.?|GmbH|S\.A\.|Pte\.?|Private Limited)(\s|$)'
    cleaned = re.sub(suffixes_pattern, '', name, flags=re.IGNORECASE)

    # Remove extra whitespace
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()

    # If cleaning removed everything (e.g., name was just "Limited"), use original
    if not cleaned:
        return name.strip()

    # Title case if all caps (looks better in UI)
    if cleaned.isupper() and len(cleaned) > 3:
        cleaned = cleaned.title()

    return cleaned
