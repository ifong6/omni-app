"""
Temp test: LlamaParse logo detection with GPT-4o multimodal model.

Pipeline:
  1. LlamaParse (agentic_plus) — parse page 1, extract all embedded images
  2. GPT-4o-mini vision — classify each image: is it a company logo? (the real filter)
  3. Download only confirmed logos

Usage:
    cd backend
    python -m tests.test_llamaparse_logo_detect [path_to_pdf] [--download-images] [--images-dir path]

    (Without args, defaults to test_files/test_pdf.pdf)

Requires:
    - LLAMA_CLOUD_API_KEY in .env.local  (LlamaParse extraction)
    - OPENROUTER_API_KEY in .env.local       (openai/gpt-4o-mini via OpenRouter)
"""

import os
import sys
from pathlib import Path
from typing import Tuple, Any, Optional, List
from urllib.request import urlopen, Request

import httpx
from dotenv import load_dotenv
from llama_cloud import LlamaCloud

# ── Load env ──────────────────────────────────────────────────────────────
_backend_dir = Path(__file__).resolve().parent.parent
_repo_root = _backend_dir.parent
load_dotenv(dotenv_path=_repo_root / ".env.local", override=True)
load_dotenv(dotenv_path=_backend_dir / ".env.local", override=True)

LLAMA_API_KEY = os.environ.get("LLAMA_CLOUD_API_KEY", "")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")

# ── Logo detection prompt ─────────────────────────────────────────────────
LOGO_DETECTION_PROMPT = """\
Extract any company logo or brand imagery visible in this region.
Describe the logo: company name, visual appearance (colors, shape, text), and position.
"""

# NOTE: crop_box only affects text/markdown parsing, NOT image extraction.
# LlamaParse extracts ALL embedded images from the PDF structure regardless.
# GPT-4o-mini vision classification (step 2) is the real image filter.


def parse_args(argv: List[str]) -> tuple[Optional[str], bool, Optional[str]]:
    """
    Returns: (pdf_path, download_images, images_dir)
    - pdf_path: first non-flag arg
    - download_images: True if --download-images present
    - images_dir: value after --images-dir if provided
    """
    pdf_path: Optional[str] = None
    download_images = False
    images_dir: Optional[str] = None

    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--download-images":
            download_images = True
            i += 1
            continue
        if a == "--images-dir":
            if i + 1 >= len(argv):
                raise SystemExit("[ERROR] --images-dir requires a path value")
            images_dir = argv[i + 1]
            i += 2
            continue
        if a.startswith("-"):
            raise SystemExit(f"[ERROR] Unknown flag: {a}")
        # first positional arg becomes pdf_path
        if pdf_path is None:
            pdf_path = a
        else:
            # extra positional args are unexpected
            raise SystemExit(f"[ERROR] Unexpected extra argument: {a}")
        i += 1

    return pdf_path, download_images, images_dir


def parse_pdf(pdf_path: str, download_images: bool = False, images_dir: Optional[str] = None) -> Tuple[str, str, List[dict]]:
    """Parse PDF with LlamaCloud SDK using agentic_plus tier + logo detection prompt."""
    if not LLAMA_API_KEY:
        raise RuntimeError("LLAMA_CLOUD_API_KEY is not set in environment.")

    client = LlamaCloud(api_key=LLAMA_API_KEY)

    print(f"[CONFIG] Tier: agentic_plus | Model: GPT-4o (via LlamaCloud)")
    print(f"[UPLOAD] Sending {Path(pdf_path).name} to LlamaParse...")
    if download_images:
        print("[CONFIG] Will download images from presigned URLs")

    with open(pdf_path, "rb") as f:
        result = client.parsing.parse(
            tier="agentic_plus",
            version="latest",
            upload_file=f,
            expand=["markdown", "images_content_metadata"],
            agentic_options={
                "custom_prompt": LOGO_DETECTION_PROMPT,
            },
            output_options={
                "markdown": {
                    "tables": {"output_tables_as_markdown": False},
                },
                "images_to_save": ["embedded"],
            },
            page_ranges={"max_pages": 1},  # logo is on page 1
            disable_cache=True,
            verbose=True,
            timeout=300.0,
        )

    print(f"[JOB]    Job ID: {result.job.id}")
    print(f"[JOB]    Status: {result.job.status}")

    md = _extract_markdown(result)

    # Step 1: get all candidate images from the cropped header region
    candidates = _get_images_list(result)
    _print_images_metadata(result)

    # Step 2: classify each candidate via LLM vision (no download needed)
    logos, classification_log = _classify_images(candidates)
    print(f"[LOGO]   {len(logos)} confirmed logo(s) out of {len(candidates)} candidate(s)")

    # Step 3: clean output folder and download confirmed logos
    if download_images and logos:
        out_dir = Path(images_dir) if images_dir else _default_images_dir(pdf_path)
        _clean_images_dir(out_dir)
        downloaded = _download_images(logos, out_dir)
        print(f"[IMAGES] Downloaded {downloaded} logo file(s) to: {out_dir}")

    return md, result.job.id, classification_log


# ── LLM Vision Classification ─────────────────────────────────────────────

def _is_company_logo(image_url: str) -> Tuple[bool, str]:
    """
    Use GPT-4o-mini vision to classify whether an image is a company logo.

    Sends the presigned URL directly to OpenAI — no download needed.
    Returns (is_logo: bool, reason: str).
    """
    if not OPENROUTER_API_KEY:
        return True, "OPENROUTER_API_KEY not set — skipping classification"

    resp = httpx.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "openai/gpt-4o-mini",
            "messages": [{
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "Is this image a company or enterprise logo / brand mark? "
                            "A logo is a graphical symbol, wordmark, or icon that represents "
                            "a company brand — typically found in document headers.\n"
                            "It is NOT: a rubber stamp, a seal, a signature, a table, "
                            "a chart, a decorative border, or a photo.\n\n"
                            "Reply in this exact format:\n"
                            "LOGO: yes or no\n"
                            "REASON: one short sentence"
                        ),
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": image_url, "detail": "low"},
                    },
                ],
            }],
            "max_tokens": 50,
        },
        timeout=30.0,
    )
    resp.raise_for_status()
    answer = resp.json()["choices"][0]["message"]["content"].strip()

    is_logo = "yes" in answer.lower().split("logo:")[-1].split("\n")[0].lower()
    return is_logo, answer


def _classify_images(images: List[Any]) -> Tuple[List[Any], List[dict]]:
    """
    Run each candidate image through LLM vision to confirm it's a company logo.
    Returns (confirmed_logos, classification_log).
    """
    log: List[dict] = []

    if not OPENROUTER_API_KEY:
        print("[WARN]   OPENROUTER_API_KEY not set — skipping LLM classification, keeping all candidates")
        for i, img in enumerate(images):
            fname = getattr(img, "filename", None) or f"image_{i}"
            log.append({"filename": fname, "is_logo": True, "reason": "OPENROUTER_API_KEY not set — skipped"})
        return images, log

    confirmed = []
    for i, img in enumerate(images):
        filename = getattr(img, "filename", None) or f"image_{i}"
        url = getattr(img, "presigned_url", None)
        if not url:
            continue

        print(f"[CHECK]  Classifying {filename}...")
        is_logo, reason = _is_company_logo(url)
        status = "LOGO" if is_logo else "SKIP"
        print(f"         [{status}] {reason}")

        log.append({"filename": filename, "is_logo": is_logo, "reason": reason})
        if is_logo:
            confirmed.append(img)

    return confirmed, log


def _clean_images_dir(out_dir: Path) -> None:
    """Remove all files in the output directory for a clean test run."""
    if not out_dir.exists():
        return
    removed = 0
    for f in out_dir.iterdir():
        if f.is_file():
            f.unlink()
            removed += 1
    if removed:
        print(f"[CLEAN]  Removed {removed} old file(s) from {out_dir}")


def _default_images_dir(pdf_path: str) -> Path:
    p = Path(pdf_path)
    return p.parent / f"{p.stem}_llamaparse_images"


def _get_images_list(result: Any) -> List[Any]:
    icm = getattr(result, "images_content_metadata", None)
    if not icm:
        return []
    images = getattr(icm, "images", None)
    return list(images) if images else []


def _print_images_metadata(result: Any) -> None:
    """
    v2: result.images_content_metadata is an object, not a list.
    Expected shape:
      images_content_metadata.total_count
      images_content_metadata.images -> list[ { filename, presigned_url, ... } ]
    """
    icm = getattr(result, "images_content_metadata", None)
    if not icm:
        print("[IMAGES] None (images_content_metadata not expanded or no images saved)")
        return

    images = getattr(icm, "images", None) or []
    total = getattr(icm, "total_count", None)
    count = total if isinstance(total, int) else len(images)

    print(f"[IMAGES] Found {count} image(s)")

    for i, img in enumerate(images):
        filename = getattr(img, "filename", None) or getattr(img, "name", None) or f"image_{i}"
        content_type = getattr(img, "content_type", "unknown")
        size_bytes = getattr(img, "size_bytes", "unknown")
        presigned_url = getattr(img, "presigned_url", None)

        print(f"         - {filename} | {content_type} | {size_bytes} bytes")
        if presigned_url:
            print(f"           url: {presigned_url}")


def _download_images(images: List[Any], out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0

    for i, img in enumerate(images):
        url = getattr(img, "presigned_url", None)
        if not url:
            # Some entries might not have a URL; skip gracefully
            continue

        filename = getattr(img, "filename", None) or f"image_{i}.bin"
        # ensure filename is safe-ish
        filename = filename.replace("/", "_").replace("\\", "_").strip()
        if not filename:
            filename = f"image_{i}.bin"

        out_path = out_dir / filename

        try:
            # S3 presigned URLs may require a user-agent header in some environments
            req = Request(url, headers={"User-Agent": "omnigence-llamaparse-debugger/1.0"})
            with urlopen(req, timeout=60) as resp:
                data = resp.read()
            out_path.write_bytes(data)
            count += 1
            print(f"[DL]     {filename} ({len(data)} bytes)")
        except Exception as e:
            print(f"[DL-ERR] Failed {filename}: {e}")

    return count


def _extract_markdown(result: Any) -> str:
    """Extract markdown text from the parse result, including headers/footers if present."""
    md_obj = getattr(result, "markdown", None)
    if md_obj:
        pages = getattr(md_obj, "pages", None)
        if pages:
            parts = []
            for page in pages:
                header = getattr(page, "header", None)
                if header:
                    parts.append(f'<div class="doc-header">{header}</div>')

                page_md = getattr(page, "markdown", None)
                if page_md:
                    parts.append(page_md)

                footer = getattr(page, "footer", None)
                if footer:
                    parts.append(f'<div class="doc-footer">{footer}</div>')
            return "\n\n".join(parts)

        if isinstance(md_obj, str):
            return md_obj

    if isinstance(result, dict):
        return result.get("markdown", str(result))
    return str(result)


def main():
    # ── Args ──────────────────────────────────────────────────────────────
    pdf_arg, download_images, images_dir = parse_args(sys.argv[1:])

    # ── Resolve PDF path ──────────────────────────────────────────────────
    if pdf_arg:
        pdf_path = pdf_arg
    else:
        sample = _repo_root / "test_files" / "test_pdf.pdf"
        if sample.exists():
            pdf_path = str(sample)
            print(f"[INFO]   No PDF arg given, using: {sample.name}")
        else:
            print("Usage: python -m tests.test_llamaparse_logo_detect <path_to_pdf> [--download-images] [--images-dir path]")
            print("       No default PDF found at test_files/test_pdf.pdf")
            sys.exit(1)

    if not Path(pdf_path).exists():
        print(f"[ERROR]  File not found: {pdf_path}")
        sys.exit(1)

    # ── Clean previous results ─────────────────────────────────────────
    old_md = Path(pdf_path).with_suffix(".logo_detect_result.md")
    old_html = Path(pdf_path).with_suffix(".logo_detect_result.html")
    for old in (old_md, old_html):
        if old.exists():
            old.unlink()
            print(f"[CLEAN]  Removed {old.name}")

    images_out = Path(images_dir) if images_dir else Path(pdf_path).parent / f"{Path(pdf_path).stem}_llamaparse_images"
    _clean_images_dir(images_out)

    print("=" * 70)
    print("  LlamaParse Logo Detection Test (GPT-4o via agentic_plus)")
    print("=" * 70)
    print()

    # ── Parse ─────────────────────────────────────────────────────────────
    markdown, job_id, classification_log = parse_pdf(pdf_path, download_images=download_images, images_dir=images_dir)

    # ── Output ────────────────────────────────────────────────────────────
    print()
    print("=" * 70)
    print("  RESULT")
    print("=" * 70)
    if markdown:
        print(markdown)

    # ── Save to file ──────────────────────────────────────────────────────
    output_path = Path(pdf_path).with_suffix(".logo_detect_result.md")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("# Logo Detection Result\n\n")
        f.write(f"**Source:** {Path(pdf_path).name}\n")
        f.write("**Model:** GPT-4o via LlamaParse (agentic_plus)\n")
        f.write(f"**Job ID:** {job_id}\n\n")
        f.write("---\n\n")

        # Classification reasoning
        f.write("## Image Classification (GPT-4o-mini)\n\n")
        if classification_log:
            for entry in classification_log:
                icon = "✅" if entry["is_logo"] else "❌"
                f.write(f"### {icon} `{entry['filename']}`\n\n")
                f.write(f"```\n{entry['reason']}\n```\n\n")
        else:
            f.write("_No images found in header region._\n\n")

        # LlamaParse markdown from header region
        if markdown:
            f.write("---\n\n")
            f.write("## LlamaParse Header Content\n\n")
            f.write(markdown)
            f.write("\n")

    print(f"[SAVED]  Result written to: {output_path}")

    # ── Save HTML output ──────────────────────────────────────────────────
    if markdown:
        html_path = Path(pdf_path).with_suffix(".logo_detect_result.html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write("<!doctype html>\n<html><head><meta charset='utf-8'>\n")
            f.write("<title>Logo Detection Result</title>\n")
            f.write("<style>body{font-family:sans-serif;max-width:900px;margin:2em auto;padding:0 1em;}"
                    "table{border-collapse:collapse;width:100%;}th,td{border:1px solid #ccc;padding:6px 10px;text-align:left;}"
                    ".logo-card{border:1px solid #ddd;border-radius:8px;padding:12px;margin:8px 0;}"
                    ".pass{border-left:4px solid #22c55e;}.fail{border-left:4px solid #ef4444;}"
                    "code{background:#f3f4f6;padding:2px 6px;border-radius:3px;}</style>\n")
            f.write("</head><body>\n")
            f.write(f"<h1>Logo Detection Result</h1>\n")
            f.write(f"<p><b>Source:</b> {Path(pdf_path).name} | <b>Job:</b> {job_id}</p>\n")

            # Classification cards
            f.write("<h2>Image Classification (GPT-4o-mini via OpenRouter)</h2>\n")
            if classification_log:
                for entry in classification_log:
                    cls = "pass" if entry["is_logo"] else "fail"
                    icon = "&#9989;" if entry["is_logo"] else "&#10060;"
                    f.write(f'<div class="logo-card {cls}">\n')
                    f.write(f"<p>{icon} <code>{entry['filename']}</code></p>\n")
                    f.write(f"<pre>{entry['reason']}</pre>\n")
                    f.write("</div>\n")
            else:
                f.write("<p><em>No images found.</em></p>\n")

            # LlamaParse content
            f.write("<hr>\n<h2>LlamaParse Content</h2>\n")
            f.write(markdown)
            f.write("\n</body></html>\n")

        print(f"[SAVED]  HTML written to: {html_path}")


if __name__ == "__main__":
    main()


# # basic
# python -m tests.test_llamaparse_logo_detect

# # parse a specific PDF and download images next to it
# python -m tests.test_llamaparse_logo_detect /path/to/foo.pdf --download-images

# # download images to a custom folder
# python -m tests.test_llamaparse_logo_detect foo.pdf --download-images --images-dir /tmp/foo_imgs
