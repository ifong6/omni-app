"""
Strip filled data from generated HTML templates.

Produces an empty HTML skeleton (elements only, no values) suitable for
storage as layout_html and later autofill by autofill.py.
"""
from bs4 import BeautifulSoup


# *--------------------------------------------------* #
# *----------------- Core Logic -----------------* #
# *--------------------------------------------------* #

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
    # Use BeautifulSoup to parse the HTML content for manipulation.
    soup = BeautifulSoup(html_content, "html.parser")

    # STEP 1: Clear values from all <input> elements.
    # This resets text inputs, number inputs, etc., to be empty.
    for an_input in soup.find_all("input"):
        an_input["value"] = ""

    # STEP 2: Clear content from all <textarea> elements.
    for textarea in soup.find_all("textarea"):
        textarea.string = ""

    # STEP 3: Clear the inner content of any element that has a `data-field-key`.
    # This handles elements like <span>, <div>, or <p> that display data.
    # We exclude inputs and textareas since they are handled above.
    for element in soup.find_all(attrs={"data-field-key": True}):
        if element.name not in ["input", "textarea"]:
            element.clear()

    # STEP 4: Specifically handle data tables (e.g., for line items).
    # It finds the table body (tbody) and replaces all its content with a single
    # placeholder row to indicate that this is where line items will be added.
    for table in soup.find_all("table", attrs={"data-field-key": "line_items"}):
        tbody = table.find("tbody")
        if tbody:
            # Remove all existing rows from the table body.
            tbody.clear()
            # Create and insert a new placeholder row.
            placeholder_row = soup.new_tag("tr")
            placeholder_cell = soup.new_tag("td")
            placeholder_cell.string = "Line items will be populated here."
            placeholder_cell["colspan"] = "99"  # Colspan to span across all columns.
            placeholder_row.append(placeholder_cell)
            tbody.append(placeholder_row)

    return str(soup)
