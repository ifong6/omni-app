"""
Shared Constants

Central location for all enum values and constants used across the application.
These values match the database schema enums.
"""
from typing import List, Dict

# =============================================================================
# Database Enum Values
# =============================================================================

# Domain types - highest level classification
VALID_DOMAINS: List[str] = [
    "engineering_finance",
]

# Service line types - type of engineering service
VALID_SERVICE_LINES: List[str] = [
    "design",
    "inspection",
]

# Document types - what kind of document is being processed
VALID_DOC_TYPES: List[str] = [
    "quotation",
    "purchase-order",
    "invoice",
    "receipt",
    "delivery-order",
]

# Field types - data types for template fields
VALID_FIELD_TYPES: List[str] = [
    "text",
    "date",
    "currency",
    "number",
    "table",
]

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
    "purchase-order": "Purchase Order",
    "contract": "Contract",
}

# =============================================================================
# Default Table Columns
# =============================================================================

# Default column definitions for line items table
DEFAULT_TABLE_COLUMNS: List[Dict[str, str]] = [
    {"key": "item_no", "label": "Item Number", "type": "number"},
    {"key": "item_description", "label": "Item Description", "type": "text"},
    {"key": "item_quantity", "label": "Item Quantity", "type": "number"},
    {"key": "item_unit", "label": "Item Unit", "type": "text"},
    {"key": "item_unit_price_mop", "label": "Unit Price (MOP)", "type": "currency"},
    {"key": "item_subtotal_mop", "label": "Subtotal (MOP)", "type": "currency"},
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
