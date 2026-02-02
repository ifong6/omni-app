"""
Strip filled data from generated HTML templates.

Produces an empty HTML skeleton (elements only, no values) suitable for
storage as layout_html and later autofill by autofill.py.
"""
from bs4 import BeautifulSoup


def strip_data_from_html(html_content: str) -> str:
    """
    Remove all filled-in data from HTML, leaving only the structure.

    - Clears value on all <input> elements.
    - Clears content of all <textarea> elements.
    - Clears content of elements with data-field-key (except input/textarea).
    - Replaces line items <tbody> with a single placeholder row.

    Args:
        html_content: Full HTML document string (e.g. from generate_html_from_pdf).

    Returns:
        HTML string with same structure but no data values.
    """
    soup = BeautifulSoup(html_content, "html.parser")

    # Clear input values
    for an_input in soup.find_all("input"):
        an_input["value"] = ""

    # Clear textarea content
    for textarea in soup.find_all("textarea"):
        textarea.string = ""

    # Clear contenteditable elements with data-field-key (these hold editable data)
    for element in soup.find_all(attrs={"data-field-key": True, "contenteditable": "true"}):
        if element.name not in ["input", "textarea"]:
            for content in list(element.contents):
                if isinstance(content, str):
                    content.replace_with("")
            if not element.find():
                element.string = ""
    
    # Clear span.value and div.value elements (display-only values)
    for value_span in soup.find_all("span", class_="value"):
        value_span.string = ""
    
    for value_div in soup.find_all("div", class_="value"):
        for content in list(value_div.contents):
            if isinstance(content, str):
                content.replace_with("")

    # Replace table body with a placeholder
    for table in soup.find_all("table", attrs={"data-field-key": "line_items"}):
        tbody = table.find("tbody")
        if tbody:
            tbody.clear()
            placeholder_row = soup.new_tag("tr")
            placeholder_cell = soup.new_tag("td")
            placeholder_cell.string = "Line items will be populated here."
            placeholder_cell["colspan"] = "99"
            placeholder_row.append(placeholder_cell)
            tbody.append(placeholder_row)

    return str(soup)
