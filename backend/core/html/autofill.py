"""
HTML Autofill

Fills HTML skeletons with extracted data values.
Uses data attributes in the HTML to map values to fields.
"""
import re
import html as html_module
from typing import Dict, List, Optional


def autofill_html(template: Dict, extracted_data: Dict) -> Dict:
    """
    Auto-fill a template with extracted data.
    
    Maps extracted data fields to template fields by key and fills
    the HTML skeleton with the values.
    
    Args:
        template: Template dict with 'fields' and 'layout_html'
        extracted_data: Extracted data from PDF
    
    Returns:
        Filled template dict with:
        - template_id: Original template ID
        - template_name: Original template name
        - doc_type: Document type
        - fields: List of fields with 'value' added
        - layout_html: HTML with values filled in
        - filled_at: Will be set by caller
    """
    filled_fields = []
    template_fields = template.get("fields", [])
    
    # Flatten nested data structure for easier matching
    data_map = _flatten_dict(extracted_data)
    
    # Track values for HTML filling
    field_values = {}
    
    for field in template_fields:
        field_key = field.get("key", "")
        
        # Find matching value
        value = _find_value(field_key, data_map)
        
        # Create filled field
        filled_field = field.copy()
        filled_field["value"] = value
        filled_fields.append(filled_field)
        
        # Store for HTML filling
        field_values[field_key] = value
    
    # Fill HTML skeleton
    html_skeleton = template.get("layout_html", "")
    filled_html = fill_html_skeleton(html_skeleton, field_values, extracted_data)
    
    return {
        "template_id": template.get("id"),
        "template_name": template.get("name"),
        "doc_type": template.get("doc_type"),
        "fields": filled_fields,
        "layout_html": filled_html,
        "filled_at": None,
    }


def fill_html_skeleton(
    html: str,
    field_values: Dict,
    raw_data: Dict
) -> str:
    """
    Fill an HTML skeleton with extracted values.
    
    Args:
        html: HTML skeleton with data-field-key attributes
        field_values: Dictionary of field_key -> value
        raw_data: Original extracted data (for line items, etc.)
    
    Returns:
        HTML with values filled into the appropriate fields
    """
    if not html:
        return html
    
    # Fill regular input fields
    html = _fill_input_fields(html, field_values)
    
    # Fill inputs inside divs with data-field-key
    html = _fill_div_inputs(html, field_values)
    
    # Fill textarea elements
    html = _fill_textareas(html, field_values)
    
    # Fill totals section
    html = _fill_totals(html, field_values)
    
    # Fill line items table
    html = _fill_line_items(html, raw_data)
    
    return html


def _find_value(field_key: str, data_map: Dict) -> Optional[str]:
    """Find a value in the data map, trying exact and case-insensitive matches."""
    if field_key in data_map:
        return data_map[field_key]
    
    # Try case-insensitive match
    for data_key, data_value in data_map.items():
        if data_key.lower() == field_key.lower():
            return data_value
    
    return None


def _format_value(value, field_type: str = "text") -> str:
    """Format a value for display based on field type."""
    if value is None:
        return ""
    
    if isinstance(value, (int, float)):
        if field_type == "currency":
            return f"{value:,.2f}"
        elif field_type == "number":
            if isinstance(value, float) and value == int(value):
                return str(int(value))
            return str(value)
    
    return html_module.escape(str(value))


def _fill_input_fields(html: str, field_values: Dict) -> str:
    """Fill input elements with data-field-key attributes."""
    
    def replace_input(match):
        full_match = match.group(0)
        field_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not field_key_match:
            return full_match
        
        field_key = field_key_match.group(1)
        value = field_values.get(field_key)
        
        field_type_match = re.search(r'data-field-type="([^"]+)"', full_match)
        field_type = field_type_match.group(1) if field_type_match else "text"
        
        formatted_value = _format_value(value, field_type)
        return re.sub(r'value="[^"]*"', f'value="{formatted_value}"', full_match)
    
    return re.sub(
        r'<input[^>]+data-field-key="[^"]+"[^>]*>',
        replace_input,
        html
    )


def _fill_div_inputs(html: str, field_values: Dict) -> str:
    """Fill inputs inside divs that have data-field-key attributes."""
    
    def replace_div_input(match):
        full_match = match.group(0)
        div_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not div_key_match:
            return full_match
        
        field_key = div_key_match.group(1)
        value = field_values.get(field_key)
        
        def update_input(input_match):
            input_tag = input_match.group(0)
            field_type_match = re.search(r'data-field-type="([^"]+)"', input_tag)
            field_type = field_type_match.group(1) if field_type_match else "text"
            formatted_value = _format_value(value, field_type)
            return re.sub(r'value="[^"]*"', f'value="{formatted_value}"', input_tag)
        
        return re.sub(r'<input[^>]*>', update_input, full_match)
    
    return re.sub(
        r'<div[^>]+data-field-key="[^"]+"[^>]*>.*?</div>',
        replace_div_input,
        html,
        flags=re.DOTALL
    )


def _fill_textareas(html: str, field_values: Dict) -> str:
    """Fill textarea elements with values."""
    
    def replace_textarea(match):
        full_match = match.group(0)
        field_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not field_key_match:
            return full_match
        
        field_key = field_key_match.group(1)
        value = field_values.get(field_key)
        formatted_value = _format_value(value)
        
        return re.sub(
            r'(<textarea[^>]*>)(</textarea>)',
            rf'\1{formatted_value}\2',
            full_match
        )
    
    return re.sub(
        r'<div[^>]+data-field-key="[^"]+"[^>]*>.*?<textarea[^>]*></textarea>.*?</div>',
        replace_textarea,
        html,
        flags=re.DOTALL
    )


def _fill_totals(html: str, field_values: Dict) -> str:
    """Fill totals section span values."""
    
    def replace_totals_value(match):
        full_match = match.group(0)
        field_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not field_key_match:
            return full_match
        
        field_key = field_key_match.group(1)
        value = field_values.get(field_key)
        formatted_value = _format_value(value, "currency")
        
        return re.sub(
            r'(<span class="value">)[^<]*(</span>)',
            rf'\1{formatted_value}\2',
            full_match
        )
    
    return re.sub(
        r'<div[^>]+class="totals-row[^"]*"[^>]+data-field-key="[^"]+"[^>]*>.*?</div>',
        replace_totals_value,
        html,
        flags=re.DOTALL
    )


def _fill_line_items(html: str, raw_data: Dict) -> str:
    """Fill line items table with data."""
    line_items = raw_data.get("line_items", [])
    
    if not line_items:
        return html
    
    # Build table rows HTML
    rows_html = ""
    for item in line_items:
        rows_html += "\n                    <tr>"
        
        # Standard columns
        columns = [
            ("line_no", "number"),
            ("description", "text"),
            ("quantity", "number"),
            ("unit", "text"),
            ("unit_price_mop", "currency"),
            ("subtotal_mop", "currency"),
        ]
        
        for col_key, col_type in columns:
            value = item.get(col_key, "")
            formatted = _format_value(value, col_type)
            align_class = "number" if col_type == "number" else ("currency" if col_type == "currency" else "")
            rows_html += f'\n                        <td class="{align_class}">{formatted}</td>'
        
        rows_html += "\n                    </tr>"
    
    # Replace empty-row placeholder with actual rows
    return re.sub(
        r'<tbody>\s*<tr class="empty-row">.*?</tr>\s*</tbody>',
        f"<tbody>{rows_html}\n                </tbody>",
        html,
        flags=re.DOTALL
    )


def _flatten_dict(data: Dict, parent_key: str = "", sep: str = "_") -> Dict:
    """
    Flatten a nested dictionary.
    
    Example: {'customer': {'name': 'ABC'}} -> {'customer_name': 'ABC'}
    """
    items = []
    
    for k, v in data.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        
        if isinstance(v, dict):
            items.extend(_flatten_dict(v, new_key, sep=sep).items())
        elif isinstance(v, list):
            for i, item in enumerate(v):
                if isinstance(item, dict):
                    items.extend(_flatten_dict(item, f"{new_key}_{i}", sep=sep).items())
                else:
                    items.append((f"{new_key}_{i}", item))
        else:
            items.append((new_key, v))
    
    return dict(items)
