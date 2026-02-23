from typing import Dict, Any
from bs4 import BeautifulSoup
import re

from feature.template_engine.interfaces.base_interfaces import IDocumentHydrator
from shared.constants import (
    DEFAULT_FIELD_TYPE,
    DEFAULT_CURRENCY_CODE,
    DEFAULT_CURRENCY_SYMBOL,
    DEFAULT_CURRENCY_DECIMALS,
)


class TemplateHydrator(IDocumentHydrator):
    """
    Implements Loading/Hydration phase following the revised ETL plan.
    Specifically handles data anchoring with unique data-field-key attributes.
    """

    def __init__(self):
        pass

    def inject_data(self, html_skeleton: str, data: Dict[str, Any]) -> str:
        """
        Implements the Loading phase of ETL:
        1. Retrieve the Master Template
        2. Use BeautifulSoup to find elements with data-field-key attributes
        3. Inject extracted JSON data into the DOM to produce the final document
        4. Ensure every dynamic value is wrapped in an element containing a unique data-field-key attribute
        """
        if not html_skeleton:
            return html_skeleton

        soup = BeautifulSoup(html_skeleton, 'html.parser')

        # Handle basic data dictionary injection
        for field_key, field_value in data.items():
            # Skip non-key fields that are collections (e.g. "fields" key)  
            if field_key == "fields":
                continue
                
            # Find elements with exact data-field-key attribute match
            elements = soup.find_all(attrs={"data-field-key": field_key})
            for element in elements:
                self._inject_value(element, field_value)

        # Handle fields that are lists of dicts (e.g., table rows, form fields)
        fields_list = data.get("fields", [])
        if isinstance(fields_list, list):
            for field in fields_list:
                if not isinstance(field, dict):
                    continue
                    
                if "key" in field and "value" in field:
                    field_key = field["key"]
                    field_value = field["value"]
                    
                    # Find elements with this specific field key
                    elements = soup.find_all(attrs={"data-field-key": field_key}) 
                    for element in elements:
                        self._inject_value(element, field_value)
                        
                        # If the field has more complex attributes like field_type, we can customize the injection
                        field_type = field.get("field_type", DEFAULT_FIELD_TYPE)
                        self._enhance_element_with_type(element, field_type, field_value)

        # Additional validation post-injection
        # Ensure every dynamic value has been properly anchored (though this is primarily for templates)
        return str(soup)

    def _inject_value(self, element, value):
        """
        Helper to inject a value into an element based on the element type and value type.
        Ensures proper assignment based on the content type and HTML element.
        """
        if element is None:
            return
            
        # Determine if value is complex (dict/list) for nested data injection
        if isinstance(value, (dict, list)):
            # For complex data types like table rows, use a special handler
            if isinstance(value, list) and element.name == 'tbody':
                # Handle table rows
                self._inject_table_rows(element, value)
            else:
                # Convert dict/list to string representation
                element.string = str(value)
        else:
            # Simple value - handle text injection based on element type
            if element.name in ['input', 'textarea', 'select']:
                element['value'] = value
            elif element.name in ['option', 'span', 'div', 'p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
                element.clear()  # Clear existing content
                element.string = str(value)  # Set the new content
            else:
                element.string = str(value)

    def _inject_table_rows(self, tbody_element, rows):
        """Inject data into table body"""
        tbody_element.clear()
        
        for row_data in rows:
            tr = tbody_element.find_parent('table').new_tag('tr')
            
            # Add cells for each column in the row
            for col_key, col_val in row_data.items():
                td = tbody_element.find_parent('table').new_tag('td')
                if col_key == 'data-field-key':
                    # Special handling for data-field-key - add to the cell itself
                    td.attrs['data-field-key'] = col_val
                else:
                    td.string = str(col_val)
                tr.append(td)
                
            tbody_element.append(tr)

    def _enhance_element_with_type(self, element, field_type, value):
        """
        Enhance an element based on its field type
        """
        if element and field_type == "date":
            # Add formatting for date fields
            if element.name in ['div', 'span', 'p']:
                element.string = str(value)
        elif element and field_type == "currency":
            # Currency formatting — uses centralized currency config
            if element.name in ['div', 'span', 'p']:
                try:
                    fmt = f"{{:,.{DEFAULT_CURRENCY_DECIMALS}f}}"
                    formatted_value = f"{DEFAULT_CURRENCY_CODE} {DEFAULT_CURRENCY_SYMBOL}{fmt.format(float(value))}"
                    element.string = formatted_value
                except (ValueError, TypeError):
                    element.string = str(value)
        elif element and field_type == "number":
            # Number formatting
            if element.name in ['div', 'span', 'p']:
                try:
                    formatted_value = f"{float(value):,.2f}"
                    element.string = formatted_value
                except (ValueError, TypeError):
                    element.string = str(value)