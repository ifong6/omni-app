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

    # Clear elements with data-field-key, but keep the element itself
    for element in soup.find_all(attrs={"data-field-key": True}):
        if element.name not in ["input", "textarea"]:
            element.clear()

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
