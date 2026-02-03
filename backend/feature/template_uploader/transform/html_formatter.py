# *--------------------------------------------------* #
# *--------------- HTML Formatter -----------------* #
# *--------------------------------------------------* #

from bs4 import BeautifulSoup

def format_html(html_content: str) -> str:
    """
    Beautify an HTML string to make it well-formatted and readable.

    Args:
        html_content: A string containing raw HTML.

    Returns:
        A prettified HTML string with standard indentation.
    """
    if not html_content:
        return ""
    
    soup = BeautifulSoup(html_content, "html.parser")
    return soup.prettify()
