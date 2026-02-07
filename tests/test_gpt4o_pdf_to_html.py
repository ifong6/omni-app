"""
Temp test: Parse PDF to clean HTML using GPT-4o-mini via OpenRouter.

Pipeline:
  1. PyMuPDF — convert PDF page(s) to images
  2. GPT-4o-mini (OpenRouter) — generate clean HTML from page images
  3. Save HTML to a dedicated output folder

Usage:
    cd <repo_root>
    python -m tests.test_gpt4o_pdf_to_html [path_to_pdf]

    (Without args, defaults to test_files/test_pdf.pdf)

Requires:
    - OPENROUTER_API_KEY in .env.local
"""

import os
import sys
import base64
import fitz  # PyMuPDF
import httpx
from pathlib import Path
from typing import List

from dotenv import load_dotenv

# ── Load env ──────────────────────────────────────────────────────────────
_tests_dir = Path(__file__).resolve().parent
_repo_root = _tests_dir.parent
load_dotenv(dotenv_path=_repo_root / ".env.local", override=True)

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")

# ── Prompt ────────────────────────────────────────────────────────────────
HTML_GENERATION_PROMPT = """\
Convert this document page image into clean, semantic HTML.

STRICT RULES:
1. OUTPUT ONLY the HTML content — no markdown, no code fences, no explanation.
2. Tables: preserve all table structure (<table>, <thead>, <tbody>, <tr>, <th>, <td>).
   - Keep numeric values (prices, quantities, totals, dates) ONLY inside table cells.
   - Do NOT add row numbers or index columns that are not in the original.
3. REMOVE completely — do not include in the output:
   - Any watermarks or background watermark text.
   - Any digital signatures or signature images.
   - Any handwritten signature text/names (e.g. cursive names in signature areas).
   - Any company stamps or seals.
   - Signature labels like "审核:", "审批:", "制单人:" should remain, but their VALUES must be empty.
4. Standalone numbers outside of tables (like page numbers, line numbers) — REMOVE them.
5. Preserve:
   - Document title / headers
   - Company info (name, address, phone, fax)
   - All form fields and their labels
   - All table data (items, prices, quantities, totals)
   - Terms and conditions text (备注, 交易条款, etc.)
6. Use clean, minimal CSS inline or in a <style> block for readability.
   - Use border-collapse for tables, reasonable padding, sans-serif font.
7. The HTML should be a complete standalone page (<html>, <head>, <body>).
"""


def pdf_pages_to_images(pdf_path: str, dpi: int = 200) -> List[bytes]:
    """Convert each PDF page to a PNG image using PyMuPDF."""
    doc = fitz.open(pdf_path)
    images = []
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    for page in doc:
        pix = page.get_pixmap(matrix=matrix)
        images.append(pix.tobytes("png"))
    doc.close()
    return images


def image_to_html(image_bytes: bytes, page_num: int) -> str:
    """Send a page image to GPT-4o-mini via OpenRouter and get HTML back."""
    if not OPENROUTER_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set in environment.")

    b64 = base64.b64encode(image_bytes).decode("utf-8")
    data_url = f"data:image/png;base64,{b64}"

    print(f"[LLM]    Sending page {page_num} to GPT-4o-mini...")

    resp = httpx.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "openai/gpt-4o-mini",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": HTML_GENERATION_PROMPT},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }
            ],
            "max_tokens": 8000,
        },
        timeout=120.0,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"].strip()

    # Strip markdown code fences if the model wraps output
    if content.startswith("```html"):
        content = content[len("```html"):].strip()
    if content.startswith("```"):
        content = content[3:].strip()
    if content.endswith("```"):
        content = content[:-3].strip()

    return content


def clean_output_dir(out_dir: Path) -> None:
    """Remove old files from the output directory."""
    if not out_dir.exists():
        return
    removed = 0
    for f in out_dir.iterdir():
        if f.is_file():
            f.unlink()
            removed += 1
    if removed:
        print(f"[CLEAN]  Removed {removed} old file(s) from {out_dir}")


def main():
    # ── Resolve PDF path ──────────────────────────────────────────────────
    if len(sys.argv) > 1:
        pdf_path = sys.argv[1]
    else:
        sample = _tests_dir / "test_files" / "test_pdf.pdf"
        if sample.exists():
            pdf_path = str(sample)
            print(f"[INFO]   No PDF arg given, using: {sample.name}")
        else:
            print("Usage: python -m tests.test_gpt4o_pdf_to_html <path_to_pdf>")
            print("       No default PDF found at test_files/test_pdf.pdf")
            sys.exit(1)

    if not Path(pdf_path).exists():
        print(f"[ERROR]  File not found: {pdf_path}")
        sys.exit(1)

    # ── Output folder ─────────────────────────────────────────────────────
    out_dir = _tests_dir / "output_files"
    clean_output_dir(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 70)
    print("  PDF → HTML via GPT-4o-mini (OpenRouter)")
    print("=" * 70)
    print()

    # ── Convert PDF to images ─────────────────────────────────────────────
    print(f"[PDF]    Converting {Path(pdf_path).name} to images...")
    page_images = pdf_pages_to_images(pdf_path)
    print(f"[PDF]    {len(page_images)} page(s) extracted")

    # ── Generate HTML per page ────────────────────────────────────────────
    all_html_parts = []
    for i, img_bytes in enumerate(page_images):
        page_num = i + 1
        html = image_to_html(img_bytes, page_num)
        all_html_parts.append(html)

        # Save individual page HTML
        page_path = out_dir / f"page_{page_num}.html"
        page_path.write_text(html, encoding="utf-8")
        print(f"[SAVED]  {page_path.name}")

    # ── Combine into single file ──────────────────────────────────────────
    stem = Path(pdf_path).stem
    combined_path = out_dir / f"{stem}_combined.html"

    if len(all_html_parts) == 1:
        # Single page — use as-is
        combined_path.write_text(all_html_parts[0], encoding="utf-8")
    else:
        # Multi-page — wrap in a single HTML document
        combined = (
            "<!doctype html>\n<html><head><meta charset='utf-8'>\n"
            f"<title>{stem}</title>\n"
            "<style>body{font-family:sans-serif;max-width:960px;margin:2em auto;padding:0 1em;}"
            ".page-break{border-top:2px dashed #ccc;margin:2em 0;padding-top:1em;}"
            "table{border-collapse:collapse;width:100%;}th,td{border:1px solid #ccc;padding:6px 10px;}</style>\n"
            "</head><body>\n"
        )
        for i, part in enumerate(all_html_parts):
            if i > 0:
                combined += f'<div class="page-break"><small>Page {i + 1}</small></div>\n'
            combined += part + "\n"
        combined += "</body></html>\n"
        combined_path.write_text(combined, encoding="utf-8")

    print(f"\n[SAVED]  Combined HTML: {combined_path}")
    print(f"[DONE]   Output folder: {out_dir}")


if __name__ == "__main__":
    main()


# # basic (uses default test_files/test_pdf.pdf)
# python -m tests.test_gpt4o_pdf_to_html

# # specific PDF
# python -m tests.test_gpt4o_pdf_to_html /path/to/invoice.pdf
