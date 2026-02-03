"""
HTML Skeleton Generator

Generates clean, professional HTML document templates dynamically
from extracted fields. Supports all document types.
"""
from typing import Dict, List
from datetime import datetime

from ....core.constants import SECTION_ORDER, FULL_WIDTH_FIELDS  # core.constants still exists


# *--------------------------------------------------* #
# *----------------- Core Logic -----------------* #
# *--------------------------------------------------* #

def generate_html_skeleton(
    fields: List[Dict],
    doc_type: str = "quotation",
    template_name: str = "",
    company_name_zh: str = "",
    company_name_en: str = "",
    company_location: str = "",
) -> str:
    """
    Generate a clean HTML form skeleton from template fields.
    
    Args:
        fields: List of field dictionaries (used for field mapping)
        doc_type: Document type (quotation, invoice, receipt)
        template_name: Optional template name
        company_name_zh: Chinese company name
        company_name_en: English company name
        company_location: Company location/industry tag
    
    Returns:
        Complete HTML document string
    """
    current_date = datetime.now().strftime("%Y-%m-%d")
    
    # Document type configurations
    doc_config = {
        "quotation": {
            "title_zh": "報價單",
            "title_en": "QUOTATION SHEET",
            "subtitle": "Official quotation",
            "number_prefix": "[INV/Q]",
        },
        "invoice": {
            "title_zh": "發票",
            "title_en": "INVOICE",
            "subtitle": "Official invoice",
            "number_prefix": "[INV]",
        },
        "receipt": {
            "title_zh": "收據",
            "title_en": "RECEIPT",
            "subtitle": "Official receipt",
            "number_prefix": "[RCP]",
        },
        "purchase-order": {
            "title_zh": "採購單",
            "title_en": "PURCHASE ORDER",
            "subtitle": "Official purchase order",
            "number_prefix": "[PO]",
        },
        "delivery-order": {
            "title_zh": "送貨單",
            "title_en": "DELIVERY ORDER",
            "subtitle": "Official delivery order",
            "number_prefix": "[DO]",
        },
    }

    # Fallback for unknown doc types
    fallback_title = doc_type.replace("-", " ").upper()
    config = doc_config.get(doc_type, {
        "title_zh": "",
        "title_en": fallback_title,
        "subtitle": f"Official {doc_type.replace('-', ' ')}",
        "number_prefix": "[DOC]",
    })
    
    # Build dynamic body from fields
    sections_html = _build_sections_html(fields)

    return f'''<!DOCTYPE html>
<html lang="zh-Hant">
<head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{config["title_en"]} — Document</title>

    <!-- Fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com" />
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Noto+Sans+TC:wght@400;500;700;900&display=swap" rel="stylesheet" />

    <!-- Libraries -->
    <script src="https://cdn.jsdelivr.net/npm/es6-promise@4/dist/es6-promise.auto.min.js" defer></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/html2pdf.js/0.10.1/html2pdf.bundle.min.js" defer></script>

{_get_styles()}
</head>
<body>
    <div class="container">
        <div class="card" data-doc-type="{doc_type}">

            <!-- Header -->
            <div class="header">
                <div class="brand">
                    <h1 data-field-key="company_name_zh" contenteditable="true">{company_name_zh or "公司名稱"}</h1>
                    <div class="en" data-field-key="company_name_en" contenteditable="true">{company_name_en or "COMPANY NAME, LTD."}</div>
                    <span class="pill" data-field-key="company_location" contenteditable="true">{company_location or "Location • Industry"}</span>
                </div>
                <div class="meta">
                    <div>
                        <span>[編號]</span>
                        <strong data-field-key="document_number" contenteditable="true">{config["number_prefix"]}-XXX-YY-NO-VER</strong>
                    </div>
                    <div>
                        <span>日期</span>
                        <strong data-field-key="document_date" contenteditable="true">{current_date}</strong>
                    </div>
                </div>
            </div>

            <!-- Title -->
            <div class="title">{config["title_zh"]} {config["title_en"]}</div>
            <div class="subtitle">— {config["subtitle"]} —</div>

            <!-- Dynamic sections from extracted fields -->
{sections_html}

        </div>
    </div>
</body>
</html>'''


# *---------------------------------------------------* #
# *----------------- Private Helpers -----------------* #
# *---------------------------------------------------* #

def _build_sections_html(fields: List[Dict]) -> str:
    """
    Build HTML sections dynamically from extracted fields.

    Groups fields by section, sorts sections by SECTION_ORDER,
    sorts fields within sections by order_index, and renders
    each field based on its field_type.
    """
    import html as html_module

    if not fields:
        return '            <div class="section"><p class="muted">No fields extracted</p></div>'

    # Group fields by section
    sections: Dict[str, List[Dict]] = {}
    for field in fields:
        section_name = field.get("section") or "Other"
        sections.setdefault(section_name, []).append(field)

    # Sort sections by SECTION_ORDER, unknowns at end
    order_map = {name: i for i, name in enumerate(SECTION_ORDER)}

    def section_sort_key(name: str) -> int:
        return order_map.get(name, len(SECTION_ORDER))

    sorted_section_names = sorted(sections.keys(), key=section_sort_key)

    parts = []
    for section_name in sorted_section_names:
        section_fields = sorted(sections[section_name], key=lambda f: f.get("order_index", 0))
        parts.append(_render_section(section_name, section_fields))

    return "\n".join(parts)

def _render_section(section_name: str, fields: List[Dict]) -> str:
    """Render a single section with its fields."""
    import html as html_module

    # Separate table fields from scalar fields
    table_fields = [f for f in fields if f.get("field_type") == "table"]
    scalar_fields = [f for f in fields if f.get("field_type") != "table"]

    parts = []

    # Render scalar fields as a section
    if scalar_fields:
        has_multiple = len(scalar_fields) > 1
        # Use grid layout for sections with multiple short fields
        all_short = all(f.get("key", "") not in FULL_WIDTH_FIELDS for f in scalar_fields)
        grid_class = " grid-2" if has_multiple and all_short else ""

        inner = []
        for field in scalar_fields:
            inner.append(_render_scalar_field(field))

        parts.append(
            f'            <div class="section{grid_class}" data-section="{html_module.escape(section_name)}">\\n'
            + "\n".join(inner)
            + "\n            </div>"
        )

    # Render table fields
    for field in table_fields:
        parts.append(_render_table_field(section_name, field))

    return "\n".join(parts)

def _render_scalar_field(field: Dict) -> str:
    """Render a single scalar field as an editable key-value row."""
    import html as html_module

    key = html_module.escape(field.get("key", ""))
    label = html_module.escape(field.get("label", key))
    field_type = field.get("field_type", "text")

    # Use <strong> for currency/number to match autofill.py patterns
    if field_type == "currency":
        value_el = f'<strong data-field-key="{key}" contenteditable="true"></strong>'
    else:
        value_el = f'<span data-field-key="{key}" contenteditable="true"></span>'

    return (
        f'                <div class="kv">\\n'
        f'                    <div class="label">{label}</div>\\n'
        f'                    <div>{value_el}</div>\\n'
        f'                </div>'
    )

def _render_table_field(section_name: str, field: Dict) -> str:
    """Render a table field with columns from metadata."""
    import html as html_module

    key = html_module.escape(field.get("key", ""))
    metadata = field.get("metadata", {})
    columns = metadata.get("columns", [])

    if not columns:
        columns = [
            {"key": "item_no", "label": "#", "type": "number"},
            {"key": "description", "label": "Description", "type": "text"},
            {"key": "quantity", "label": "Qty", "type": "number"},
            {"key": "unit_price", "label": "Unit Price", "type": "currency"},
            {"key": "subtotal", "label": "Subtotal", "type": "currency"},
        ]

    # Build column headers
    col_headers = []
    for col in columns:
        col_type = col.get("type", "text")
        align_class = "num" if col_type == "number" else ("right" if col_type == "currency" else "")
        col_label = html_module.escape(col.get("label", col.get("key", "")))
        col_headers.append(f'                            <th class="{align_class}">{col_label}</th>')

    col_count = len(columns)

    return (
        f'            <div class="table-wrap" data-section="{html_module.escape(section_name)}">\\n'
        f'                <table data-field-key="{key}">\\n'
        f'                    <thead>\\n'
        f'                        <tr>\\n'
        + "\n".join(col_headers) + "\n"
        f'                        </tr>\\n'
        f'                    </thead>\\n'
        f'                    <tbody data-line-items>\\n'
        f'                        <tr class="empty-row">\\n'
        f'                            <td colspan="{col_count}" class="empty-cell">\\n'
        f'                                Line items will appear here\\n'
        f'                            </td>\\n'
        f'                        </tr>\\n'
        f'                    </tbody>\\n'
        f'                </table>\\n'
        f'            </div>'
    )

def _get_styles() -> str:
    """Return the embedded CSS styles matching the reference design."""
    return '''<style>
    :root {
        --bg: #f7f7f8;
        --card: #ffffff;
        --ink: #0f172a;
        --muted: #64748b;
        --border: #e5e7eb;
        --brand: #111827;
        --accent: #0ea5e9;
        --row: #fafafa;
        --danger: #ef4444;
    }

    * { box-sizing: border-box; }

    html, body {
        margin: 0;
        padding: 0;
        background: var(--bg);
        color: var(--ink);
        font: 14px/1.6 "Inter", "Noto Sans TC", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Apple Color Emoji", "Segoe UI Emoji", "Segoe UI Symbol";
    }

    .container {
        max-width: 960px;
        margin: 40px auto;
        padding: 24px;
    }

    .card {
        background: var(--card);
        border-radius: 16px;
        box-shadow: 0 10px 25px rgba(0,0,0,0.06);
        overflow: hidden;
        border: 1px solid var(--border);
    }

    /* Header */
    .header {
        padding: 28px 28px 8px;
        border-bottom: 1px solid var(--border);
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 16px;
        flex-wrap: wrap;
    }

    .brand {
        display: flex;
        flex-direction: column;
        gap: 6px;
    }

    .brand h1 {
        margin: 0;
        font-size: 22px;
        letter-spacing: 1.2px;
        font-family: "Noto Sans TC", Inter, sans-serif;
    }

    .brand .en {
        font-weight: 600;
        font-size: 12px;
        color: var(--muted);
        letter-spacing: 0.6px;
    }

    .meta {
        display: grid;
        gap: 6px;
        font-size: 13px;
        min-width: 280px;
    }

    .meta div {
        display: flex;
        justify-content: space-between;
        gap: 12px;
    }

    .pill {
        display: inline-block;
        border: 1px solid var(--border);
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 12px;
        color: var(--muted);
        width: max-content;
    }

    /* Title */
    .title {
        padding: 14px 28px 0;
        font-size: 24px;
        font-weight: 800;
        text-align: center;
        letter-spacing: 1px;
    }

    .subtitle {
        text-align: center;
        color: var(--muted);
        margin-top: 0;
        margin-bottom: 12px;
        font-size: 12px;
    }

    /* Sections */
    .section {
        padding: 20px 28px;
    }

    .grid-2 {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 20px;
    }

    .kv {
        display: grid;
        gap: 4px;
    }

    .kv .label {
        color: var(--muted);
        font-size: 12px;
    }

    .badge {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background: #111827;
        color: #fff;
        border-radius: 999px;
        padding: 6px 12px;
        font-weight: 700;
        letter-spacing: 0.5px;
        font-size: 12px;
    }

    .badge .sub {
        opacity: 0.9;
        font-weight: 600;
    }

    /* Table */
    .table-wrap {
        padding: 0 28px;
    }

    table {
        width: 100%;
        table-layout: fixed;
        border-collapse: separate;
        border-spacing: 0;
        border: 1px solid var(--border);
        border-radius: 12px;
        overflow: hidden;
    }

    thead th {
        background: var(--row);
        color: var(--muted);
        font-weight: 700;
        text-align: left;
        font-size: 12px;
        padding: 10px;
        border-bottom: 1px solid var(--border);
    }

    tbody td {
        padding: 10px;
        border-bottom: 1px solid var(--border);
        vertical-align: middle;
    }

    tbody tr:last-child td {
        border-bottom: none;
    }

    tbody tr:hover {
        background: var(--row);
    }

    .num {
        text-align: center;
        white-space: nowrap;
    }

    .right {
        text-align: right;
        white-space: nowrap;
    }

    .muted {
        color: var(--muted);
    }

    .empty-cell {
        text-align: center;
        color: var(--muted);
        font-style: italic;
        padding: 40px 10px !important;
    }

    /* Buttons */
    .btns {
        display: flex;
        gap: 10px;
        flex-wrap: wrap;
        margin: 10px 0 16px;
    }

    .btn {
        appearance: none;
        border: 1px solid var(--border);
        background: #fff;
        border-radius: 10px;
        padding: 8px 12px;
        cursor: pointer;
        font-weight: 600;
        font-size: 14px;
    }

    .btn.primary {
        background: #0ea5e9;
        color: #fff;
        border-color: #0ea5e9;
    }

    .btn.danger {
        border-color: var(--danger);
        color: var(--danger);
        background: #fff;
    }

    /* Total */
    .total {
        display: flex;
        justify-content: flex-end;
        padding: 16px 0 0;
    }

    .total-card {
        min-width: 340px;
        border: 1px solid var(--border);
        border-radius: 12px;
        overflow: hidden;
    }

    .total-row {
        display: flex;
        justify-content: space-between;
        padding: 12px 16px;
        font-weight: 600;
        border-bottom: 1px solid var(--border);
    }

    .total-row:last-child {
        border-bottom: none;
        background: #fafafa;
        font-size: 18px;
    }

    .total-row .value {
        font-family: "SF Mono", Monaco, "Cascadia Code", monospace;
    }

    /* Footer */
    .footer {
        padding: 22px 28px 28px;
        color: var(--muted);
        font-size: 12px;
    }

    .footer p {
        margin: 0;
        line-height: 1.8;
    }

    /* Signature Section */
    .signature-section {
        padding: 0 28px 28px;
    }

    .signature-box {
        border: 1px solid var(--border);
        border-radius: 12px;
        overflow: hidden;
    }

    .signature-header {
        background: var(--row);
        padding: 12px 20px;
        font-weight: 700;
        font-size: 14px;
        border-bottom: 1px solid var(--border);
    }

    .signature-content {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 20px;
        padding: 20px;
        min-height: 120px;
    }

    .signature-column {
        display: flex;
        flex-direction: column;
        gap: 16px;
    }

    .signature-field {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 14px;
    }

    .signature-field label {
        font-weight: 600;
        white-space: nowrap;
        font-size: 16px;
    }

    .signature-field .value {
        flex: 1;
        border-bottom: 1px solid var(--border);
        padding: 4px 0;
        min-width: 0;
        min-height: 24px;
    }

    /* Editable fields */
    [contenteditable="true"] {
        outline: 2px dashed transparent;
        border-radius: 6px;
        transition: outline-color 0.15s, background 0.15s;
    }

    [contenteditable="true"]:focus {
        outline-color: #dbeafe;
        background: #f8fafc;
    }

    /* Input styling */
    input[type="number"]::-webkit-outer-spin-button,
    input[type="number"]::-webkit-inner-spin-button {
        -webkit-appearance: none;
        margin: 0;
    }

    input[type="number"] {
        -moz-appearance: textfield;
    }

    .cell-input {
        width: 100%;
        border: none;
        background: transparent;
        font: inherit;
    }

    .cell-input.num {
        text-align: center;
    }

    .cell-input.price {
        text-align: right;
    }

    .cell-desc {
        overflow-wrap: anywhere;
        word-break: break-word;
    }

    /* Responsive */
    @media (max-width: 860px) {
        .grid-2 {
            grid-template-columns: 1fr;
        }
        .signature-content {
            grid-template-columns: 1fr;
        }
        .header {
            flex-direction: column;
        }
        .meta {
            min-width: auto;
            width: 100%;
        }
        .total-card {
            min-width: auto;
            width: 100%;
        }
        .right, .num {
            text-align: left;
        }
        .table-wrap {
            max-width: 100%;
            overflow-x: auto;
        }
    }

    /* Print */
    @media print {
        html, body {
            background: #fff;
        }
        .container {
            margin: 0;
            padding: 0;
            max-width: none;
        }
        .card {
            border: none;
            box-shadow: none;
            border-radius: 0;
        }
        .no-print,
        .btns {
            display: none !important;
        }
        [contenteditable="true"]:focus {
            outline: none;
            background: transparent;
        }
        .signature-section {
            page-break-inside: avoid;
            display: block !important;
        }
        .footer {
            page-break-inside: avoid;
        }
    }
</style>'''
