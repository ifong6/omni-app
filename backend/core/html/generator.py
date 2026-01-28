"""
HTML Skeleton Generator

Generates clean HTML form skeletons from template field definitions.
The generated HTML includes data attributes for easy autofill integration.
"""
from typing import Dict, List, Tuple

from core.constants import (
    SECTION_ORDER,
    DOC_TYPE_TITLES,
    LINE_ITEM_COLUMNS,
    FULL_WIDTH_FIELDS,
)


def generate_html_skeleton(
    fields: List[Dict],
    doc_type: str = "quotation",
    template_name: str = ""
) -> str:
    """
    Generate a clean HTML form skeleton from template fields.
    
    Creates an HTML document with empty input fields organized by section,
    ready to be filled with extracted data.
    
    Args:
        fields: List of field dictionaries with keys: key, label, field_type, section
        doc_type: Document type (quotation, invoice, receipt, etc.)
        template_name: Optional template name for display in header
    
    Returns:
        Complete HTML document string with form fields
    """
    # Group and sort fields by section
    sorted_sections = _group_fields_by_section(fields)
    
    # Get document title
    doc_title = DOC_TYPE_TITLES.get(doc_type, doc_type.title())
    
    # Build HTML document
    html_parts = [
        _generate_html_head(doc_title, doc_type, template_name),
    ]
    
    # Render each section
    for section_name, section_fields in sorted_sections:
        if section_name == "Line Items":
            html_parts.append(_render_line_items_section(section_name, section_fields))
        elif section_name == "Totals":
            html_parts.append(_render_totals_section(section_name, section_fields))
        else:
            html_parts.append(_render_regular_section(section_name, section_fields))
    
    # Close HTML
    html_parts.append(_generate_html_footer())
    
    return "\n".join(html_parts)


def _group_fields_by_section(fields: List[Dict]) -> List[Tuple[str, List[Dict]]]:
    """Group fields by section and sort according to SECTION_ORDER."""
    sections = {}
    
    for field in fields:
        section = field.get("section", "Other")
        if section not in sections:
            sections[section] = []
        sections[section].append(field)
    
    # Sort fields within each section
    for section in sections:
        sections[section].sort(key=lambda f: f.get("order_index", 0))
    
    # Sort sections by predefined order
    sorted_sections = []
    for sec_name in SECTION_ORDER:
        if sec_name in sections:
            sorted_sections.append((sec_name, sections[sec_name]))
    
    # Add remaining sections not in predefined order
    for sec_name in sections:
        if sec_name not in SECTION_ORDER:
            sorted_sections.append((sec_name, sections[sec_name]))
    
    return sorted_sections


def _generate_html_head(title: str, doc_type: str, template_name: str) -> str:
    """Generate HTML head and document header."""
    template_name_html = f'<p class="template-name">{template_name}</p>' if template_name else ""
    
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    {_get_embedded_styles()}
</head>
<body>
    <div class="document-form" data-doc-type="{doc_type}">
        <header class="form-header">
            <h1>{title}</h1>
            {template_name_html}
        </header>'''


def _generate_html_footer() -> str:
    """Generate HTML closing tags."""
    return '''
    </div>
</body>
</html>'''


def _render_regular_section(section_name: str, fields: List[Dict]) -> str:
    """Render a regular form section with input fields."""
    html = f'''
        <section class="form-section" data-section="{section_name}">
            <h2>{section_name}</h2>
            <div class="fields-grid">'''
    
    for field in fields:
        field_html = _render_field(field)
        if field_html:
            html += field_html
    
    html += '''
            </div>
        </section>'''
    
    return html


def _render_field(field: Dict) -> str:
    """Render a single form field."""
    field_key = field.get("key", "")
    field_label = field.get("label", field_key)
    field_type = field.get("field_type", "text")
    required = field.get("required", False)
    
    # Skip table fields in regular sections
    if field_type == "table":
        return ""
    
    # Determine input type and styling
    input_type = "text"
    extra_class = ""
    full_width = field_key in FULL_WIDTH_FIELDS
    
    if field_type == "number":
        input_type = "number"
    elif field_type == "date":
        input_type = "date"
    elif field_type == "currency":
        input_type = "text"
        extra_class = "currency"
    elif field_type == "textarea":
        full_width = True
    
    # Build class string
    field_class = "form-field"
    if full_width:
        field_class += " full-width"
    if extra_class:
        field_class += f" {extra_class}"
    
    required_html = '<span class="required">*</span>' if required else ""
    
    if field_type == "textarea":
        return f'''
                <div class="{field_class}" data-field-key="{field_key}">
                    <label>{field_label}{required_html}</label>
                    <textarea placeholder="" data-field-type="{field_type}"></textarea>
                </div>'''
    else:
        return f'''
                <div class="{field_class}" data-field-key="{field_key}">
                    <label>{field_label}{required_html}</label>
                    <input type="{input_type}" value="" placeholder="" data-field-type="{field_type}" />
                </div>'''


def _render_line_items_section(section_name: str, fields: List[Dict]) -> str:
    """Render the line items section as a table."""
    # Separate column fields
    column_fields = [f for f in fields if f.get("key", "").startswith("item_")]
    
    html = f'''
        <section class="line-items-section" data-section="{section_name}">
            <h2>{section_name}</h2>
            <table class="line-items-table" data-field-key="line_items">
                <thead>
                    <tr>'''
    
    for col_key, col_label, col_type in LINE_ITEM_COLUMNS:
        # Find matching field to get actual label
        matching_field = next((f for f in column_fields if f.get("key") == col_key), None)
        label = matching_field.get("label", col_label) if matching_field else col_label
        align_class = "number" if col_type in ("number", "currency") else ""
        html += f'''
                        <th class="{align_class}" data-column-key="{col_key}">{label}</th>'''
    
    html += '''
                    </tr>
                </thead>
                <tbody>
                    <tr class="empty-row">
                        <td colspan="6">Line items will appear here when data is filled</td>
                    </tr>
                </tbody>
            </table>
        </section>'''
    
    return html


def _render_totals_section(section_name: str, fields: List[Dict]) -> str:
    """Render the totals section with currency display."""
    html = f'''
        <section class="form-section totals-section" data-section="{section_name}">
            <h2>{section_name}</h2>
            <div class="totals-grid">'''
    
    for field in fields:
        field_key = field.get("key", "")
        field_label = field.get("label", field_key)
        is_total = "total" in field_key.lower() and "sub" not in field_key.lower()
        row_class = "totals-row grand-total" if is_total else "totals-row"
        
        html += f'''
                <div class="{row_class}" data-field-key="{field_key}">
                    <label>{field_label}</label>
                    <span class="value"></span>
                </div>'''
    
    html += '''
            </div>
        </section>'''
    
    return html


def _get_embedded_styles() -> str:
    """Return the embedded CSS styles for the HTML skeleton."""
    return '''<style>
        * {
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            line-height: 1.6;
            color: #1a1a1a;
            background: #fff;
            padding: 40px;
            max-width: 900px;
            margin: 0 auto;
        }
        .document-form {
            background: #fff;
            border: 1px solid #e5e5e5;
            border-radius: 8px;
            overflow: hidden;
        }
        .form-header {
            background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%);
            color: white;
            padding: 30px 40px;
            text-align: center;
        }
        .form-header h1 {
            font-size: 28px;
            font-weight: 600;
            margin-bottom: 8px;
        }
        .form-header .template-name {
            font-size: 14px;
            opacity: 0.9;
        }
        .form-section {
            padding: 24px 40px;
            border-bottom: 1px solid #e5e5e5;
        }
        .form-section:last-child {
            border-bottom: none;
        }
        .form-section h2 {
            font-size: 16px;
            font-weight: 600;
            color: #4f46e5;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #e5e5e5;
        }
        .fields-grid {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 20px;
        }
        .fields-grid.single-column {
            grid-template-columns: 1fr;
        }
        .form-field {
            display: flex;
            flex-direction: column;
        }
        .form-field.full-width {
            grid-column: span 2;
        }
        .form-field label {
            font-size: 12px;
            font-weight: 600;
            color: #666;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 6px;
        }
        .form-field label .required {
            color: #ef4444;
            margin-left: 2px;
        }
        .form-field input,
        .form-field textarea,
        .form-field select {
            padding: 10px 14px;
            border: 1px solid #d1d5db;
            border-radius: 6px;
            font-size: 14px;
            color: #1a1a1a;
            background: #f9fafb;
            transition: border-color 0.2s, box-shadow 0.2s;
        }
        .form-field input:focus,
        .form-field textarea:focus,
        .form-field select:focus {
            outline: none;
            border-color: #4f46e5;
            box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.1);
            background: #fff;
        }
        .form-field input[readonly],
        .form-field textarea[readonly] {
            background: #fff;
            cursor: default;
        }
        .form-field textarea {
            min-height: 80px;
            resize: vertical;
        }
        .form-field input[type="number"] {
            font-family: 'SF Mono', Monaco, 'Cascadia Code', monospace;
        }
        .form-field.currency input {
            text-align: right;
        }
        
        /* Line Items Table */
        .line-items-section {
            padding: 24px 40px;
            border-bottom: 1px solid #e5e5e5;
        }
        .line-items-section h2 {
            font-size: 16px;
            font-weight: 600;
            color: #4f46e5;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #e5e5e5;
        }
        .line-items-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 14px;
        }
        .line-items-table thead {
            background: #f3f4f6;
        }
        .line-items-table th {
            padding: 12px 16px;
            text-align: left;
            font-weight: 600;
            color: #374151;
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            border-bottom: 2px solid #e5e5e5;
        }
        .line-items-table th.number,
        .line-items-table th.currency {
            text-align: right;
        }
        .line-items-table td {
            padding: 12px 16px;
            border-bottom: 1px solid #e5e5e5;
            vertical-align: middle;
        }
        .line-items-table td.number,
        .line-items-table td.currency {
            text-align: right;
            font-family: 'SF Mono', Monaco, 'Cascadia Code', monospace;
        }
        .line-items-table tbody tr:hover {
            background: #f9fafb;
        }
        .line-items-table .empty-row td {
            padding: 40px 16px;
            text-align: center;
            color: #9ca3af;
            font-style: italic;
        }
        
        /* Totals Section */
        .totals-section {
            background: #f9fafb;
        }
        .totals-grid {
            display: flex;
            flex-direction: column;
            gap: 12px;
            max-width: 400px;
            margin-left: auto;
        }
        .totals-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 8px 0;
        }
        .totals-row.grand-total {
            border-top: 2px solid #4f46e5;
            padding-top: 16px;
            margin-top: 8px;
        }
        .totals-row label {
            font-weight: 500;
            color: #374151;
        }
        .totals-row.grand-total label {
            font-weight: 700;
            font-size: 16px;
            color: #1a1a1a;
        }
        .totals-row .value {
            font-family: 'SF Mono', Monaco, 'Cascadia Code', monospace;
            font-weight: 600;
            color: #1a1a1a;
            min-width: 150px;
            text-align: right;
            padding: 8px 12px;
            background: #fff;
            border: 1px solid #d1d5db;
            border-radius: 6px;
        }
        .totals-row.grand-total .value {
            font-size: 18px;
            color: #4f46e5;
            background: #eef2ff;
            border-color: #4f46e5;
        }
        
        /* Print styles */
        @media print {
            body {
                padding: 0;
            }
            .document-form {
                border: none;
                box-shadow: none;
            }
            .form-field input,
            .form-field textarea {
                border: none;
                background: transparent;
                padding: 4px 0;
            }
        }
    </style>'''
