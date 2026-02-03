"""
HTML Autofill

Fills HTML skeletons with extracted data values.
Works with the quotation template structure using data-field-key attributes.
"""
import re
import html as html_module
from typing import Dict, List, Optional, Any

# *--------------------------------------------------* #
# *----------------- Core Logic -----------------* #
# *--------------------------------------------------* #

def autofill_html(template: Dict, extracted_data: Dict) -> Dict:
    """
    Auto-fill a template with extracted data.
    
    Maps extracted data fields to template fields by key and fills
    the HTML skeleton with the values.
    
    Args:
        template: Template dict with 'fields' and 'layout_html'
        extracted_data: Extracted data from PDF
    
    Returns:
        Filled template dict with values
    """
    filled_fields = []
    template_fields = template.get("fields", [])
    
    # STEP 1: Create a flattened dictionary of the extracted data for easy key-based lookup.
    # This simplifies access to nested data (e.g., 'customer.name' -> 'customer_name').
    data_map = _flatten_dict(extracted_data)
    
    # STEP 2: Prepare a dictionary to hold the final values that will be injected into the HTML.
    field_values = {}
    
    # STEP 3: Iterate through each field defined in the template structure.
    for field in template_fields:
        field_key = field.get("key", "")
        
        # Find the corresponding value for the current field from the extracted data.
        value = _find_value(field_key, data_map)
        
        # Create a copy of the field and populate its 'value'.
        filled_field = field.copy()
        filled_field["value"] = value
        filled_fields.append(filled_field)
        
        # Store the found value in the `field_values` dict for the final HTML filling stage.
        field_values[field_key] = value
    
    # STEP 4: Take the blank HTML skeleton and fill it with the extracted values.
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
    
    Uses data-field-key attributes to map values to elements.
    
    Args:
        html: HTML skeleton with data-field-key attributes
        field_values: Dictionary of field_key -> value
        raw_data: Original extracted data (for line items, etc.)
    
    Returns:
        HTML with values filled into the appropriate fields
    """
    if not html:
        return html
    
    # Fill contenteditable elements with data-field-key
    html = _fill_contenteditable_fields(html, field_values)
    
    # Fill span.value elements (for totals)
    html = _fill_value_spans(html, field_values)
    
    # Fill signature fields
    html = _fill_signature_fields(html, field_values)
    
    # Fill line items table
    html = _fill_line_items_table(html, raw_data)
    
    # Update total display
    html = _update_total_display(html, raw_data)
    
    return html


# *---------------------------------------------------* #
# *----------------- Private Helpers -----------------* #
# *---------------------------------------------------* #

def _find_value(field_key: str, data_map: Dict) -> Optional[Any]:
    """Find a value in the data map, trying exact and case-insensitive matches."""
    if field_key in data_map:
        return data_map[field_key]
    
    # Try case-insensitive match
    field_key_lower = field_key.lower()
    for data_key, data_value in data_map.items():
        if data_key.lower() == field_key_lower:
            return data_value
    
    # Try common key variations
    key_variations = [
        field_key.replace("_", ""),
        field_key.replace("_", "-"),
        field_key.replace("-", "_"),
    ]
    for variation in key_variations:
        if variation in data_map:
            return data_map[variation]
        for data_key, data_value in data_map.items():
            if data_key.lower() == variation.lower():
                return data_value
    
    return None


def _format_value(value: Any, field_type: str = "text") -> str:
    """Format a value for display based on field type."""
    if value is None:
        return ""
    
    if isinstance(value, bool):
        return "Yes" if value else "No"
    
    if isinstance(value, (int, float)):
        if field_type == "currency":
            return f"MOP ${value:,.2f}"
        elif field_type == "number":
            if isinstance(value, float) and value == int(value):
                return str(int(value))
            return f"{value:,.2f}" if isinstance(value, float) else str(value)
    
    return html_module.escape(str(value))


def _format_currency(value: Any) -> str:
    """Format a value as MOP currency."""
    if value is None:
        return "MOP $0.00"
    
    try:
        num_value = float(value)
        return f"MOP ${num_value:,.2f}"
    except (ValueError, TypeError):
        return f"MOP ${value}"


def _fill_contenteditable_fields(html: str, field_values: Dict) -> str:
    """Fill contenteditable elements with data-field-key attributes."""
    
    def replace_content(match):
        full_match = match.group(0)
        
        # Extract field key
        field_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not field_key_match:
            return full_match
        
        field_key = field_key_match.group(1)
        value = field_values.get(field_key)
        
        if value is None:
            return full_match
        
        formatted_value = _format_value(value)
        
        # Find the tag type and replace content
        # Match opening tag, capture everything up to closing tag
        tag_match = re.match(r'(<(\w+)[^>]*>)(.*?)(</\2>)', full_match, re.DOTALL)
        if tag_match:
            opening_tag = tag_match.group(1)
            closing_tag = tag_match.group(4)
            return f"{opening_tag}{formatted_value}{closing_tag}"
        
        return full_match
    
    # Match elements with contenteditable="true" and data-field-key
    patterns = [
        r'<(h1|div|span|strong|p)[^>]*data-field-key="[^"]+"[^>]*contenteditable="true"[^>]*>.*?</\1>',
        r'<(h1|div|span|strong|p)[^>]*contenteditable="true"[^>]*data-field-key="[^"]+"[^>]*>.*?</\1>',
    ]
    
    for pattern in patterns:
        html = re.sub(pattern, replace_content, html, flags=re.DOTALL)
    
    return html


def _fill_value_spans(html: str, field_values: Dict) -> str:
    """Fill span.value elements inside rows with data-field-key."""
    
    def replace_total_row(match):
        full_match = match.group(0)
        
        field_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not field_key_match:
            return full_match
        
        field_key = field_key_match.group(1)
        value = field_values.get(field_key)
        
        if value is None:
            return full_match
        
        formatted_value = _format_currency(value)
        
        # Replace the span.value content
        return re.sub(
            r'(<span class="value">).*?(</span>)',
            rf'\1<strong>{formatted_value}</strong>\2',
            full_match,
            flags=re.DOTALL
        )
    
    # Match total-row divs with data-field-key
    html = re.sub(
        r'<div[^>]+class="total-row"[^>]*data-field-key="[^"]+"[^>]*>.*?</div>',
        replace_total_row,
        html,
        flags=re.DOTALL
    )
    
    return html


def _fill_signature_fields(html: str, field_values: Dict) -> str:
    """Fill signature field values."""
    
    def replace_signature(match):
        full_match = match.group(0)
        
        field_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not field_key_match:
            return full_match
        
        field_key = field_key_match.group(1)
        value = field_values.get(field_key)
        
        if value is None:
            return full_match
        
        formatted_value = _format_value(value)
        
        # Replace the div.value content
        return re.sub(
            r'(<div class="value"[^>]*>)(</div>)',
            rf'\1{formatted_value}\2',
            full_match
        )
    
    # Match signature-field divs with data-field-key
    html = re.sub(
        r'<div class="signature-field">.*?<div class="value"[^>]*data-field-key="[^"]+"[^>]*>.*?</div>.*?</div>',
        replace_signature,
        html,
        flags=re.DOTALL
    )
    
    # Also try alternate order
    html = re.sub(
        r'<div class="value"[^>]*data-field-key="[^"]+"[^>]*></div>',
        replace_signature,
        html,
        flags=re.DOTALL
    )
    
    return html


def _fill_line_items_table(html: str, raw_data: Dict) -> str:
    """Fill line items table with data."""
    line_items = raw_data.get("line_items", [])
    
    if not line_items:
        return html
    
    # Build table rows
    rows_html = ""
    for idx, item in enumerate(line_items, 1):
        line_no = item.get("line_no", item.get("item_no", idx))
        description = item.get("description", item.get("item_description", ""))
        quantity = item.get("quantity", item.get("item_quantity", ""))
        unit = item.get("unit", item.get("item_unit", ""))
        unit_price = item.get("unit_price", item.get("unit_price_mop", item.get("item_unit_price", "")))
        subtotal = item.get("subtotal", item.get("subtotal_mop", item.get("item_subtotal", "")))
        
        # Format values
        desc_formatted = html_module.escape(str(description)) if description else ""
        qty_formatted = str(quantity) if quantity else ""
        unit_formatted = html_module.escape(str(unit)) if unit else ""
        
        # Format currency values
        price_formatted = ""
        if unit_price:
            try:
                price_formatted = f"${float(unit_price):,.2f}"
            except (ValueError, TypeError):
                price_formatted = str(unit_price)
        
        subtotal_formatted = ""
        if subtotal:
            try:
                subtotal_formatted = f"${float(subtotal):,.2f}"
            except (ValueError, TypeError):
                subtotal_formatted = str(subtotal)
        
        rows_html += f'''
                        <tr>
                            <td class="num">{line_no}</td>
                            <td class="cell-desc">{desc_formatted}</td>
                            <td class="num">{qty_formatted}</td>
                            <td class="num">{unit_formatted}</td>
                            <td class="right">{price_formatted}</td>
                            <td class="right">{subtotal_formatted}</td>
                        </tr>'''
    
    # Replace the empty-row with actual rows
    html = re.sub(
        r'<tbody[^>]*data-line-items[^>]*>.*?</tbody>',
        f'<tbody data-line-items>{rows_html}\\n                    </tbody>',
        html,
        flags=re.DOTALL
    )
    
    return html


def _update_total_display(html: str, raw_data: Dict) -> str:
    """Update the total amount display."""
    # Try to find total from various keys
    total = raw_data.get("total_amount") or raw_data.get("total") or raw_data.get("grand_total")
    
    if total is None:
        # Calculate from line items if not provided
        line_items = raw_data.get("line_items", [])
        if line_items:
            try:
                total = sum(
                    float(item.get("subtotal", item.get("subtotal_mop", item.get("item_subtotal", 0))) or 0)
                    for item in line_items
                )
            except (ValueError, TypeError):
                total = 0
    
    if total is not None:
        formatted_total = _format_currency(total)
        
        # Update the total row
        html = re.sub(
            r'(<div[^>]+data-field-key="total_amount"[^>]*>.*?<span class="value">).*?(</span>.*?</div>)',
            rf'\1<strong>{formatted_total}</strong>\2',
            html,
            flags=re.DOTALL
        )
    
    return html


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
            # Don't flatten lists like line_items - keep them as is
            if k in ("line_items", "items"):
                items.append((k, v))
            else:
                for i, item in enumerate(v):
                    if isinstance(item, dict):
                        items.extend(_flatten_dict(item, f"{new_key}_{i}", sep=sep).items())
                    else:
                        items.append((f"{new_key}_{i}", item))
        else:
            items.append((new_key, v))
    
    return dict(items)
