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
    "report",
    "contract",
    "others",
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

DEFAULT_DOC_TYPE: str = "others"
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
DOC_TYPE_SCAN_CHARS: int = 3000          # how far into markdown to scan for doc-type keywords
LOGO_CLASSIFY_MAX_TOKENS: int = 50
API_TIMEOUT_SECONDS: int = 30

# =============================================================================
# External Service Configuration
# =============================================================================

# LlamaCloud SDK currently accepts `tier`, not `parse_mode`.
# We keep the requested parse mode as source-of-truth and map to the SDK tier.
LLAMAPARSE_PARSE_MODE: str = "parse_document_with_agent"

LOGO_CLASSIFY_MODEL: str = os.getenv("LOGO_CLASSIFY_MODEL", "openai/gpt-4o-mini")
OPENROUTER_API_URL: str = os.getenv(
    "OPENROUTER_API_URL",
    "https://openrouter.ai/api/v1/chat/completions",
)

USER_AGENT: str = "omnigence-template-engine/1.0"

# =============================================================================
# Template Storage
# =============================================================================

from pathlib import Path as _Path

# Local SQLite files (LangGraph checkpoints, conversation memory) live in backend/, wherever the
# server was started from — a relative "./x.sqlite" made stray copies when run from the repo root.
BACKEND_DIR: _Path = _Path(__file__).resolve().parent.parent
TEMPLATE_STORAGE_DIR: _Path = _Path(__file__).resolve().parent.parent.parent / "data_local_storage" / "template_storage"
JOB_STORAGE_DIR: _Path = _Path(__file__).resolve().parent.parent.parent / "data_local_storage" / "job_storage"
QUOTATION_STORAGE_DIR: _Path = _Path(__file__).resolve().parent.parent.parent / "data_local_storage" / "quotation_storage"
INVOICE_STORAGE_DIR: _Path = _Path(__file__).resolve().parent.parent.parent / "data_local_storage" / "invoice_storage"
RECEIPT_STORAGE_DIR: _Path = _Path(__file__).resolve().parent.parent.parent / "data_local_storage" / "receipt_storage"
# Vendor bills (應付) and payments to vendors (已付) — work subcontracted for a client's job.
PAYABLE_STORAGE_DIR: _Path = _Path(__file__).resolve().parent.parent.parent / "data_local_storage" / "payable_storage"
BATCH_CACHE_DIR: _Path = JOB_STORAGE_DIR / ".batch_cache"
BATCH_RECORDS_DIR: _Path = JOB_STORAGE_DIR / ".batch_records"
LEARNED_PROFILE_FILENAME: str = "_learned.json"

# Props controlled by the frontend — never filled by the backend pipeline
SKIP_PROPS: set = {"interactive", "signature_map", "logo_map", "setProps"}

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
    "others": "Others",
}

# Document type classification priority (more-specific types checked first)
DOC_TYPE_PRIORITY: List[str] = ["invoice", "purchase", "receipt", "quotation"]

# Batch pipeline settings
BATCH_MAX_FILES: int = 10
BATCH_MAX_WORKERS: int = 3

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
