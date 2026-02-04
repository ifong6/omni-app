from typing import Dict, Any
from bs4 import BeautifulSoup

from backend.feature.template_engine.interfaces.base_interfaces import IDocumentHydrator


class TemplateHydrator(IDocumentHydrator):
    """
    Injects processed data into HTML templates.
    """

    def __init__(self):
        pass

    def inject_data(self, html_skeleton: str, data: Dict[str, Any]) -> str:
        """
        Merges JSON data into the HTML data-field-key anchors.
        """
        soup = BeautifulSoup(html_skeleton, 'html.parser')

        for field_key, field_value in data.items():
            # Find elements with data-field-key attribute
            elements = soup.find_all(attrs={"data-field-key": field_key})
            for element in elements:
                # Assuming simple text injection for now
                element.string = str(field_value)
                
        # Handle fields that are lists of dicts (e.g., table rows)
        if "fields" in data and isinstance(data["fields"], list):
            for field in data["fields"]:
                if "key" in field and "value" in field:
                    field_key = field["key"]
                    field_value = field["value"]
                    elements = soup.find_all(attrs={"data-field-key": field_key})
                    for element in elements:
                        element.string = str(field_value)

        return str(soup)
