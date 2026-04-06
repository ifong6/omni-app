import os, re, logging, json, base64, markdown2
from pathlib import Path
from typing import Any, Optional, List, Dict, Tuple
from urllib.request import urlopen, Request
from bs4 import BeautifulSoup
from feature.template_engine.interfaces.base_interfaces import IPDFParser
from feature.template_engine.models.template_models import FormField
from shared.constants import (
    VALID_DOC_TYPES,
    DEFAULT_DOC_TYPE,
    DOC_TYPE_PRIORITY,
    DOC_TYPE_SCAN_CHARS,
    LOGO_CLASSIFY_MAX_TOKENS,
    LOGO_CLASSIFY_MODEL,
    OPENROUTER_API_URL,
    API_TIMEOUT_SECONDS,
    USER_AGENT,
    LLAMAPARSE_PARSE_MODE,
)

logger = logging.getLogger(__name__)

# File extensions treated as camera photos / scans (not native digital PDFs).
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"}

try:
    from llama_cloud_services import LlamaParse, LlamaExtract
    LLAMACLOUD_AVAILABLE = True
except ImportError:
    LlamaParse = None
    LlamaExtract = None
    LLAMACLOUD_AVAILABLE = False

class LlamaPDFParser(IPDFParser):
    """
    High-fidelity PDF Parser using LlamaCloud.
    Integrated with latest SDK (agentic_options), Footer capture, and Logo extraction.
    """


    # ------------------------------------------------------------------
    # Image-specific prompt supplement.
    # Appended when the uploaded file is a photo/scan rather than a
    # native digital PDF.  Photos lack a text layer so the parser
    # tends to linearise content â€” these rules counteract that.
    # ------------------------------------------------------------------
    _IMAGE_PROMPT_SUPPLEMENT = """
        IMPORTANT â€” THIS INPUT IS A PHOTOGRAPH OR SCAN, NOT A NATIVE DIGITAL PDF.
        Camera photos and scans lack embedded text layers and structural tags,
        so the visual spatial layout is the ONLY source of truth.  Follow these
        extra rules to avoid common photo-extraction mistakes:

        1. ONE VISUAL LINE = ONE OUTPUT LINE.
           Every piece of text that occupies its own visual line in the photo
           must appear on its own line in your output.  Do NOT concatenate
           adjacent lines into a single line or paragraph.  This is the most
           critical rule for photos.

        2. HEADER / LETTERHEAD BLOCKS:
           When multiple lines of text are stacked and visually centered at the
           top of the page (company name, address, phone, etc.), output them as
           a centered multi-line block with <br> between lines.  Do NOT merge
           them into one run-on line.

        3. DOCUMENT TITLE vs. REFERENCE NUMBER:
           The document title and any reference/serial number near it are
           separate pieces of information.  Keep them on distinct lines or in
           a side-by-side layout â€” do NOT fold the number into the header
           address block.

        4. LABELED FORM FIELDS:
           Any "Label: value" pair that sits on its own printed line in the
           photo (regardless of language) must stay on its own line in the
           output as **Label:** value.  Do NOT combine multiple label-value
           pairs onto one line.

        5. HANDWRITTEN OR STAMPED TEXT:
           Transcribe handwritten and stamped entries as accurately as possible.
           Place the transcription in the same structural position (table cell,
           field value, etc.) as the handwriting appears in the photo.  If text
           is partially illegible, provide your best interpretation.

        6. PRE-PRINTED FORM STRUCTURES:
           If the photo contains pre-printed grids, checkboxes, column headers,
           or ruled sections, reproduce them as HTML table rows and columns
           preserving every column â€” even if some cells are empty.

        7. SPATIAL GROUPING:
           Text blocks that appear side-by-side in the photo must be rendered
           as side-by-side columns (borderless HTML table), not stacked
           vertically.  Text blocks stacked vertically must stay stacked â€”
           do NOT rearrange the reading order.
    """

    VALID_TIERS = {"agentic", "agentic_plus", "cost_effective", "fast"}

    def __init__(self):
        self.llamacloud_available = LLAMACLOUD_AVAILABLE

    def _build_prompt(self, doc_type: str, *, is_image: bool = False) -> str:
        """Build the full extraction prompt by combining the shared base with
        doc-type-specific guidance. Falls back to DEFAULT_DOC_TYPE if unknown.
        When *is_image* is True, appends extra rules for photo/scan inputs."""
        specific = self._DOC_TYPE_PROMPTS.get(doc_type, self._DOC_TYPE_PROMPTS[DEFAULT_DOC_TYPE])
        prompt = self._BASE_PROMPT + "\n" + specific
        if is_image:
            prompt += "\n" + self._IMAGE_PROMPT_SUPPLEMENT
        return prompt

    def analyze_pdf_vision(self, pdf_path: Path, custom_prompt: Optional[str] = None, doc_type: str = DEFAULT_DOC_TYPE) -> Dict[str, Any]:
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF not found at {pdf_path}")

        if not self.llamacloud_available:
            raise RuntimeError(
                "LlamaCloud SDK is not installed. Install it with: pip install llama-cloud-services"
            )

        # 1. Get structured markdown/HTML + embedded images from LlamaCloud (single API call)
        md_text, parse_result = self.parse_pdf(pdf_path, doc_type=doc_type)

        # 2. Extract company logo from embedded images via GPT-4o-mini classification
        logo_data_uri = self._extract_logo(parse_result)

        # 3. Normalize Chinese-style numbering into proper markdown list syntax
        md_text = self._normalize_markdown(md_text)

        # 4. Convert to HTML with Table, List, and Line-break Support
        html_body = markdown2.markdown(
            md_text,
            extras=[
                "tables",
                "fenced-code-blocks",
                "break-on-newline",   # single newlines â†’ <br> (preserves PDF line structure)
                "cuddled-lists",      # allow lists without a preceding blank line
            ],
        )
        
        # 5. Final structural wrap
        html = f"<!doctype html><html><head><meta charset='utf-8'></head><body>{html_body}</body></html>"

        # 6. Classify the document type from content
        detected_doc_type = self._classify_doc_type(md_text)
        logger.info(f"Detected document type: {detected_doc_type} (prompt was for: {doc_type})")

        result = {"layout_html": html, "fields": [], "doc_type": detected_doc_type}
        if logo_data_uri:
            result["logo_data_uri"] = logo_data_uri
        return result

    def parse_pdf(self, pdf_path: Path, doc_type: str = DEFAULT_DOC_TYPE) -> Tuple[str, Any]:
        """
        Parse PDF via LlamaCloud in a single API call.
        Returns (markdown_text, raw_parse_result) so callers can access
        both the text content and the embedded image metadata.
        Uses doc_type to select a tailored extraction prompt.
        """
        api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
        if not api_key: raise RuntimeError("LLAMA_CLOUD_API_KEY must be set.")

        tier = self._resolve_tier()
        if LlamaCloud is None:
            raise RuntimeError("LlamaCloud SDK is not installed. Install it with: pip install llama-cloud-services")
        client = LlamaCloud(api_key=api_key)

        is_image = pdf_path.suffix.lower() in IMAGE_EXTENSIONS
        guidance = self._build_prompt(doc_type, is_image=is_image)
        if is_image:
            logger.info(f"Image file detected ({pdf_path.suffix}), using image-specific prompt supplement")
        logger.info(f"Using {doc_type}-specific extraction prompt")

        output_options = {
            "markdown": {
                "tables": {"output_tables_as_markdown": False}  # Get raw HTML tables for visual fidelity
            },
            "images_to_save": ["embedded"],  # Extract embedded images (logos, icons, etc.)
        }

        with open(pdf_path, "rb") as f:
            # SDK v1.x uses agentic_options.custom_prompt for instructions
            result = client.parsing.parse(
                tier=tier,
                version="latest",
                upload_file=f,
                expand=["markdown", "images_content_metadata"],  # Text + images in one call
                output_options=output_options,
                agentic_options={
                    "custom_prompt": guidance
                }
            )

        md = self._coerce_result_to_markdown(result)
        if not md: raise RuntimeError("No markdown content returned from LlamaCloud.")
        return md, result

    # ------------------------------------------------------------------
    # Markdown pre-processor: normalizes Chinese-style numbering so that
    # markdown2 can convert them into proper <ol>/<li> elements.
    # ------------------------------------------------------------------
    def _normalize_markdown(self, md: str) -> str:
        """
        Pre-process raw markdown before markdown2 conversion:
        - Convert Chinese-style numbering (1ã€ 2ã€ or 1ï¼‰ 2ï¼‰) to markdown ordered lists.
        - Convert sub-numbering (5.1. 5.2.) to indented markdown ordered list items.
        - Ensure blank lines exist around section boundaries so markdown2 doesn't
          merge separate blocks into one paragraph.
        """
        lines = md.split("\n")
        out: list[str] = []

        # Regex patterns
        # Matches lines starting with "1ã€", "2ã€", etc. (full-width comma or ideographic comma)
        re_cn_num = re.compile(r"^(\d+)\s*[ã€ï¼Œï¼‰\)]\s*(.*)$")
        # Matches sub-numbering like "5.1.", "5.1 ", "6.1.", "7.1.1."
        # The \s* allows zero spaces (common in Chinese: "5.1.æ£€éªŒæ–¹æ³•")
        re_sub_num = re.compile(r"^(\d+\.\d+\.?)\s*(.+)$")
        # Matches common section headers that should be bold (Chinese + English).
        # Catches: "äº¤æ˜“æ¡æ¬¾ï¼š", "å¤‡æ³¨ï¼š", "Terms:", "Notes:", "Remarks:", etc.
        re_section_header = re.compile(
            r"^("
            # Chinese
            r"äº¤æ˜“æ¡æ¬¾|å¤‡æ³¨|åŒ…è£…è¦æ±‚|å“è´¨è¦æ±‚|ç­¾ç½²|ä»¥ä¸‹è‡³ç­¾å|"
            r"ä»˜æ¬¾æ¡æ¬¾|ä»˜æ¬¾æ–¹å¼|ä»˜æ¬¾æ¡ä»¶|æ¡æ¬¾åŠæ¡ä»¶|æ¡æ¬¾ä¸Žæ¡ä»¶|"
            r"ç‰¹åˆ«æ¡æ¬¾|ä¸€èˆ¬æ¡æ¬¾|é™„æ³¨|æ³¨æ„äº‹é¡¹|è¯´æ˜Ž|æ¸©é¦¨æç¤º|"
            r"å ±åƒ¹æ¢æ¬¾|æ¢æ¬¾åŠç´°å‰‡|å‚™è¨»|"
            # English (case-insensitive handled by the flag below)
            r"terms\s*(?:&|and)?\s*conditions|notes|remarks|"
            r"payment\s*terms|conditions|special\s*terms|"
            r"general\s*terms|warranty|disclaimer|"
            r"important\s*notice|validity|delivery\s*terms"
            r")\s*[ï¼š:]\s*$",
            re.IGNORECASE
        )

        prev_was_list = False

        for line in lines:
            stripped = line.strip()

            # Ensure bold section headers have a blank line before them
            if re_section_header.match(stripped):
                if out and out[-1].strip():
                    out.append("")
                # Wrap in bold if not already
                if not stripped.startswith("**"):
                    out.append(f"**{stripped}**")
                else:
                    out.append(stripped)
                out.append("")  # blank line after header
                prev_was_list = False
                continue

            # Sub-numbering (5.1., 5.2., ...) â†’ indented list item
            m_sub = re_sub_num.match(stripped)
            if m_sub:
                if not prev_was_list and out and out[-1].strip():
                    out.append("")
                out.append(f"    1. {m_sub.group(1)} {m_sub.group(2)}")
                prev_was_list = True
                continue

            # Chinese-style main numbering (1ã€, 2ï¼‰, ...) â†’ ordered list
            m_cn = re_cn_num.match(stripped)
            if m_cn:
                if not prev_was_list and out and out[-1].strip():
                    out.append("")
                out.append(f"{m_cn.group(1)}. {m_cn.group(2)}")
                prev_was_list = True
                continue

            # Regular line â€” if previous line was a list item and this is
            # non-empty non-list content, insert a blank line to close the list.
            if not stripped:
                prev_was_list = False
            elif prev_was_list:
                out.append("")
                prev_was_list = False
            out.append(line)

        return "\n".join(out)

    # ------------------------------------------------------------------
    # Document type classifier: scans the first ~500 chars of the
    # markdown (where the title / heading lives) for known keywords.
    # Falls back to "quotation" when nothing matches.
    # ------------------------------------------------------------------
    _DOC_TYPE_PATTERNS: Dict[str, List[re.Pattern]] = {
        "invoice": [
            re.compile(r"\b(tax\s+)?invoice\b", re.IGNORECASE),
            re.compile(r"ç™¼ç¥¨|å‘ç¥¨", re.IGNORECASE),
        ],
        "purchase": [
            re.compile(r"\bpurchase\s+order\b", re.IGNORECASE),
            re.compile(r"\bP\.?O\.?\b"),                         # PO / P.O.
            re.compile(r"é‡‡è´­è®¢å•|æŽ¡è³¼è¨‚å–®|é‡‡è´­å•|è¨‚è³¼å–®"),
        ],
        "receipt": [
            re.compile(r"\breceipt\b", re.IGNORECASE),
            re.compile(r"\b(official\s+)?receipt\b", re.IGNORECASE),
            re.compile(r"æ”¶æ®|æ”¶æ“š"),
        ],
        "quotation": [
            re.compile(r"\bquot(ation|e)\b", re.IGNORECASE),
            re.compile(r"å ±åƒ¹å–®|å ±åƒ¹|æŠ¥ä»·å•|æŠ¥ä»·"),
        ],
    }

    def _classify_doc_type(self, md_text: str, scan_chars: Optional[int] = None) -> str:
        """
        Determine the document type by scanning the first portion of the
        extracted markdown for known title keywords.

        Checks invoice / purchase / receipt first because they are
        more specific; quotation is checked last as the broadest match.
        Falls back to DEFAULT_DOC_TYPE if nothing matches.

        Args:
            scan_chars: Override how many chars to scan. When None, uses
                        DOC_TYPE_SCAN_CHARS (600). Pass len(md_text) to
                        scan the full content (useful for small XLSX files).
        """
        limit = scan_chars if scan_chars is not None else DOC_TYPE_SCAN_CHARS
        head = md_text[:limit]

        for doc_type in DOC_TYPE_PRIORITY:
            for pattern in self._DOC_TYPE_PATTERNS[doc_type]:
                if pattern.search(head):
                    return doc_type

        logger.info(f"No document-type keyword found in heading area â€” defaulting to {DEFAULT_DOC_TYPE}.")
        return DEFAULT_DOC_TYPE

    def _coerce_result_to_markdown(self, result: Any) -> str:
        """Fixes TypeError and captures missing header/body/footer segments."""
        if hasattr(result, "markdown") and result.markdown:
            # Handle the 'Markdown' object which contains page-level data
            if hasattr(result.markdown, "pages") and result.markdown.pages:
                parts = []
                for page in result.markdown.pages:
                    # Captures top metadata/headers
                    if hasattr(page, "header") and page.header:
                        parts.append(f'<div class="doc-header-text">{page.header}</div>')
                    
                    # Captures the main document flow
                    if hasattr(page, "markdown") and page.markdown:
                        parts.append(page.markdown)
                    
                    # Captures the tiny SAP codes and page numbers at the bottom
                    if hasattr(page, "footer") and page.footer:
                        parts.append(f'<div class="doc-footer-text">{page.footer}</div>')
                
                return "\n\n".join(parts)
            
            if isinstance(result.markdown, str):
                return result.markdown

        # Fallback for dictionaries or simplified results
        if isinstance(result, dict):
            inner = result.get("result") or {}
            return inner.get("markdown") or result.get("markdown") or str(result)

        return str(result)

    # ------------------------------------------------------------------
    # Logo extraction: pulls embedded images from the LlamaParse result,
    # classifies each with GPT-4o-mini vision, and returns the first
    # confirmed logo as a base64 data URI ready for <img src="...">.
    # ------------------------------------------------------------------
    def _extract_logo(self, parse_result: Any) -> Optional[str]:
        """
        Extract the company logo from embedded PDF images.
        Returns a full data URI string (e.g. "data:image/png;base64,...") or None.
        """
        candidates = self._get_embedded_images(parse_result)
        if not candidates:
            logger.info("No embedded images found in PDF â€” skipping logo extraction.")
            return None

        logger.info(f"Found {len(candidates)} embedded image(s), classifying for logo...")

        for img in candidates:
            url = getattr(img, "presigned_url", None)
            if not url:
                continue

            filename = getattr(img, "filename", None) or "unknown"
            is_logo, reason = self._classify_image(url)
            logger.info(f"  Image '{filename}': {'LOGO' if is_logo else 'SKIP'} â€” {reason}")

            if is_logo:
                data_uri = self._download_as_base64(url)
                if data_uri:
                    logger.info(f"  Logo captured from '{filename}'.")
                    return data_uri

        logger.info("No confirmed logo found among embedded images.")
        return None

    def _get_embedded_images(self, result: Any) -> List[Any]:
        """Extract the image list from the LlamaParse result object."""
        icm = getattr(result, "images_content_metadata", None)
        if not icm:
            return []
        images = getattr(icm, "images", None)
        return list(images) if images else []

    def _classify_image(self, image_url: str) -> Tuple[bool, str]:
        """
        Use GPT-4o-mini vision (via OpenRouter) to classify whether an image
        is a company logo. Sends the presigned URL directly â€” no download needed.
        Returns (is_logo: bool, reason: str).
        """
        api_key = os.environ.get("OPENROUTER_API_KEY", "")
        if not api_key:
            logger.warning("OPENROUTER_API_KEY not set â€” skipping logo classification.")
            return False, "OPENROUTER_API_KEY not configured"

        try:
            payload = json.dumps({
                "model": LOGO_CLASSIFY_MODEL,
                "messages": [{
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Is this image a company or enterprise logo / brand mark? "
                                "A logo is a graphical symbol, wordmark, or icon that represents "
                                "a company brand â€” typically found in document headers.\n"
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
                "max_tokens": LOGO_CLASSIFY_MAX_TOKENS,
            }).encode("utf-8")

            req = Request(
                OPENROUTER_API_URL,
                data=payload,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
            )
            with urlopen(req, timeout=API_TIMEOUT_SECONDS) as resp:
                body = json.loads(resp.read().decode("utf-8"))

            answer = body["choices"][0]["message"]["content"].strip()
            is_logo = "yes" in answer.lower().split("logo:")[-1].split("\n")[0].lower()
            return is_logo, answer

        except Exception as e:
            logger.warning(f"Logo classification request failed: {e}")
            return False, str(e)

    def _download_as_base64(self, url: str) -> Optional[str]:
        """Download image from presigned URL and return as a base64 data URI."""
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=API_TIMEOUT_SECONDS) as resp:
                data = resp.read()
                content_type = resp.headers.get("Content-Type", "image/png")

            # Determine MIME type for the data URI
            if "png" in content_type:
                mime = "image/png"
            elif "jpeg" in content_type or "jpg" in content_type:
                mime = "image/jpeg"
            elif "gif" in content_type:
                mime = "image/gif"
            elif "svg" in content_type:
                mime = "image/svg+xml"
            else:
                mime = "image/png"  # safe fallback

            b64 = base64.b64encode(data).decode("ascii")
            return f"data:{mime};base64,{b64}"

        except Exception as e:
            logger.warning(f"Failed to download logo image: {e}")
            return None

    def _resolve_tier(self) -> str:
        tier = "agentic" if LLAMAPARSE_PARSE_MODE == "parse_document_with_agent" else "agentic"
        return tier if tier in self.VALID_TIERS else "agentic"

    def extract_json_only(self, pdf_path: Path, schema: List[Dict]) -> Dict[str, Any]:
        api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
        if LlamaCloud is None:
            raise RuntimeError("LlamaCloud SDK is not installed. Install it with: pip install llama-cloud-services")
        client = LlamaCloud(api_key=api_key)
        extraction_schema = {f.get("key"): {"type": "string"} for f in schema if f.get("key")}
        with open(pdf_path, "rb") as file:
            result = client.extraction.extract(upload_file=file, schema=extraction_schema)
        return dict(result.data) if hasattr(result, "data") else {}
