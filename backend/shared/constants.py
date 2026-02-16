"""
Shared Constants

Central location for all enum values and constants used across the application.
These values match the database schema enums.

All default values are defined here so that no module needs to hardcode
magic strings like "quotation" or "engineering_finance" inline.
"""
import os
from typing import List, Dict, Set

# =============================================================================
# Database Enum Values
# =============================================================================

# Domain types - highest level classification
VALID_DOMAINS: Set[str] = {
    "engineering_finance",
}

# Document types - what kind of document is being processed
VALID_DOC_TYPES: Set[str] = {
    "quotation",
    "invoice",
    "purchase",
    "receipt",
}

# Field types - data types for template fields
VALID_FIELD_TYPES: Set[str] = {
    "text",
    "date",
    "currency",
    "number",
    "table",
}

# =============================================================================
# Default Values  (single source of truth — never hardcode these elsewhere)
# =============================================================================

DEFAULT_DOC_TYPE: str = "quotation"
DEFAULT_DOMAIN: str = "engineering_finance"
DEFAULT_FIELD_TYPE: str = "text"

# Currency / locale defaults (overridable via env vars)
DEFAULT_CURRENCY_CODE: str = os.getenv("DEFAULT_CURRENCY_CODE", "MOP")
DEFAULT_CURRENCY_SYMBOL: str = os.getenv("DEFAULT_CURRENCY_SYMBOL", "$")
DEFAULT_CURRENCY_DECIMALS: int = int(os.getenv("DEFAULT_CURRENCY_DECIMALS", "2"))

# =============================================================================
# Validation Limits  (centralised so every module shares the same thresholds)
# =============================================================================

HTML_CHAR_LIMIT: int = int(os.getenv("HTML_CHAR_LIMIT", "60000"))
TOKEN_ESTIMATE_DIVISOR: int = 4          # 1 token ≈ 4 chars
TOKEN_LIMIT_THRESHOLD: int = int(os.getenv("TOKEN_LIMIT_THRESHOLD", "50000"))

# Classifier / extraction tuning
DOC_TYPE_SCAN_CHARS: int = 600           # how far into markdown to scan for doc-type keywords
LOGO_CLASSIFY_MAX_TOKENS: int = 50
API_TIMEOUT_SECONDS: int = 30

# =============================================================================
# External Service Configuration
# =============================================================================

LLAMAPARSE_DEFAULT_TIER: str = os.getenv("LLAMAPARSE_MODE", "agentic").strip().lower()
LLAMAPARSE_VALID_TIERS: Set[str] = {"agentic", "agentic_plus", "cost_effective", "fast"}

LOGO_CLASSIFY_MODEL: str = os.getenv("LOGO_CLASSIFY_MODEL", "openai/gpt-4o-mini")
OPENROUTER_API_URL: str = os.getenv(
    "OPENROUTER_API_URL",
    "https://openrouter.ai/api/v1/chat/completions",
)

USER_AGENT: str = "omnigence-template-engine/1.0"

# =============================================================================
# Field Type Mappings
# =============================================================================

# Maps alternative/legacy field type names to valid enum values
FIELD_TYPE_MAPPINGS: Dict[str, str] = {
    "textarea": "text",
    "select": "text",
    "string": "text",
    "integer": "number",
    "float": "number",
    "decimal": "number",
    "money": "currency",
    "datetime": "date",
    "timestamp": "date",
}

# =============================================================================
# Document Layout Constants
# =============================================================================

# Standard section ordering for document templates
SECTION_ORDER: List[str] = [
    "Header",
    "Company Info",
    "Customer Info",
    "Customer",
    "Project Info",
    "Quotation Details",
    "Line Items",
    "Totals",
    "Remarks",
    "Signatures",
    "Issuer",
    "Footer",
    "Other",
]

# Human-readable document type titles
DOC_TYPE_TITLES: Dict[str, str] = {
    "quotation": "Quotation",
    "invoice": "Invoice",
    "receipt": "Receipt",
    "purchase": "Purchase Order",
    "contract": "Contract",
}

# Document type classification priority (more-specific types checked first)
DOC_TYPE_PRIORITY: List[str] = ["invoice", "purchase", "receipt", "quotation"]

# =============================================================================
# Default Table Columns
# =============================================================================

# Default column definitions for line items table
DEFAULT_TABLE_COLUMNS: List[Dict[str, str]] = [
    {"key": "item_no", "label": "Item Number", "type": "number"},
    {"key": "item_description", "label": "Item Description", "type": "text"},
    {"key": "item_quantity", "label": "Item Quantity", "type": "number"},
    {"key": "item_unit", "label": "Item Unit", "type": "text"},
    {"key": "item_unit_price", "label": "Unit Price", "type": "currency"},
    {"key": "item_subtotal", "label": "Subtotal", "type": "currency"},
]

# Standard line item columns for HTML generation
LINE_ITEM_COLUMNS: List[tuple] = [
    ("item_no", "No.", "number"),
    ("item_description", "Description", "text"),
    ("item_quantity", "Qty", "number"),
    ("item_unit", "Unit", "text"),
    ("item_unit_price", "Unit Price", "currency"),
    ("item_subtotal", "Subtotal", "currency"),
]

# Fields that should always span full width in forms
FULL_WIDTH_FIELDS: List[str] = [
    "address",
    "client_address",
    "customer_address",
    "company_address",
    "project_name",
    "remarks",
]
