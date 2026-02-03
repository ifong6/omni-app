"""
Gemini HTML Generator (via OpenRouter)

Uses Google Gemini 2.5 Flash through OpenRouter to produce a faithful
HTML reproduction of a PDF document. The LLM sees the actual PDF pages
and generates HTML that closely replicates the original layout, styling,
tables, and visual structure.
"""
import os
import base64
import logging
from pathlib import Path

import requests

# *------------------------------------------------------* #
# *------- Configurations and Initializations -------* #
# *------------------------------------------------------* #

logger = logging.getLogger(__name__)

_OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
_MODEL = "google/gemini-2.5-flash"

_SYSTEM_PROMPT = """\
You are an expert document-to-HTML template converter.

TASK:
Given a PDF document, produce a single, self-contained HTML file that replicates the
document's visual layout as a BLANK TEMPLATE - with structure preserved but ALL DATA
VALUES REMOVED/EMPTY.

CRITICAL REQUIREMENTS:
1. Replicate the EXACT layout: headers, logos/placeholders, address blocks, tables,
   signatures, footer — everything positioned as in the original.
2. KEEP static labels/headers (e.g., "Order Number:", "Date:", "Customer:", column headers).
3. REMOVE all actual data values - replace with EMPTY content or placeholder text like "___".
   - Order numbers, dates, phone numbers, addresses, amounts → EMPTY or "___"
   - Table cell data values → EMPTY
   - Totals and subtotals → EMPTY or "$0.00"
4. Use semantic HTML: <table> with <thead>/<tbody> for tabular data, NOT divs.
5. Add data-field-key="field_name" attribute on elements that will hold values:
   - e.g., <td data-field-key="order_number"></td>
   - e.g., <span data-field-key="total_amount"></span>
6. Use inline CSS or a <style> block. Do NOT reference external stylesheets or images.
7. Reproduce visual details: borders, background colors, font sizes, alignment, spacing.
8. For logos/images, use a styled placeholder <div> with descriptive text.
9. Target A4 page dimensions (210mm × 297mm) for print fidelity.
10. Output must be a COMPLETE HTML document (<!DOCTYPE html> through </html>).
11. Do NOT add commentary, explanation, or markdown fencing — output ONLY the HTML.

EXAMPLE of data stripping:
- Original: "Order #: ZADM4500607043" → Template: "Order #: <span data-field-key="order_number"></span>"
- Original: table cell "400.00" → Template: <td data-field-key="amount"></td>
"""

# *--------------------------------------------------* #
# *----------------- Core Logic -----------------* #
# *--------------------------------------------------* #

def generate_html_from_pdf(pdf_path: str | Path) -> str:
    """
    Send PDF to Gemini 2.5 Flash via OpenRouter and get back faithful HTML.

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        Complete HTML document string that replicates the PDF layout.

    Raises:
        RuntimeError: If the API key is missing or the call fails.
    """
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. "
            "Add it to .env.local or set it in your environment."
        )

    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    # Encode PDF as base64 data URL
    pdf_b64 = base64.b64encode(pdf_path.read_bytes()).decode("ascii")
    data_url = f"data:application/pdf;base64,{pdf_b64}"

    logger.info(
        "Requesting HTML generation from OpenRouter (%s): %s",
        _MODEL, pdf_path.name,
    )

    resp = requests.post(
        _OPENROUTER_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": _MODEL,
            "temperature": 0.1,
            "max_tokens": 30000,
            "messages": [
                {
                    "role": "system",
                    "content": _SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "file",
                            "file": {
                                "filename": "document.pdf",
                                "file_data": data_url,
                            },
                        },
                        {
                            "type": "text",
                            "text": (
                                "Convert this document into a BLANK HTML TEMPLATE. "
                                "Keep the exact layout and labels, but REMOVE all actual "
                                "data values (order numbers, dates, amounts, addresses, etc.). "
                                "Use semantic HTML with data-field-key attributes on value fields. "
                                "Output ONLY the HTML."
                            ),
                        },
                    ],
                },
            ],
        },
        timeout=120,
    )

    if resp.status_code != 200:
        raise RuntimeError(
            f"OpenRouter API error {resp.status_code}: {resp.text}"
        )

    data = resp.json()

    # Handle API-level errors returned in the body
    if "error" in data:
        raise RuntimeError(f"OpenRouter error: {data['error']}")

    html = data["choices"][0]["message"]["content"].strip()

    # Strip markdown code fences if the model wrapped the output
    if html.startswith("```html"):
        html = html[len("```html"):].strip()
    if html.startswith("```"):
        html = html[len("```"):].strip()
    if html.endswith("```"):
        html = html[: -len("```")].strip()

    logger.info("HTML generation complete (%d chars)", len(html))
    return html
