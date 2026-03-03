import re
import logging
from app.graph.state import DocumentState

logger = logging.getLogger(__name__)

# Patterns that typically signal where the footer begins.
_FOOTER_KEYWORDS = re.compile(
    r"(?i)"
    r"(terms?\s*(&|and)?\s*conditions|"
    r"条款|條款|備註|备注|remarks|notes|"
    r"signature|簽署|签署|"
    r"prepared\s+by|approved\s+by|"
    r"制單人|批准|審核|"
    r"warranty|disclaimer|validity)"
)

# Markdown table delimiter row (e.g. |---|---|---| or | :---: | --- |)
_TABLE_DELIMITER = re.compile(r"^\s*\|[\s:]*-+[\s:]*\|")


def chunker_node(state: DocumentState) -> dict:
    """
    Split raw markdown into header, body, and footer chunks.

    Strategy:
    - body = the first markdown table region (from the first table-header row
      through the last table row before footer keywords).
    - header = everything above the body.
    - footer = everything from the first footer-keyword line onward.
    """
    raw_md = state.get("raw_markdown", "")
    lines = raw_md.split("\n")

    table_start: int | None = None
    table_end: int | None = None
    footer_start: int | None = None

    for i, line in enumerate(lines):
        # Detect the table delimiter row (the |---|---| row under headers)
        if table_start is None and _TABLE_DELIMITER.match(line):
            # The actual table header is one line above the delimiter
            table_start = max(i - 1, 0)

        # Track the last table row (lines starting with |)
        if table_start is not None and footer_start is None:
            if line.strip().startswith("|"):
                table_end = i

        # Detect footer keywords (only after the table has started)
        if table_start is not None and footer_start is None:
            if _FOOTER_KEYWORDS.search(line):
                footer_start = i

    # Fallbacks when patterns aren't found
    if table_start is None:
        # No table detected — treat everything as body
        logger.warning("[chunker] No markdown table detected; entire content goes to body_md")
        return {"header_md": "", "body_md": raw_md, "footer_md": ""}

    if footer_start is None:
        # No footer keywords — everything after the table is footer
        footer_start = (table_end or table_start) + 1

    if table_end is None:
        table_end = footer_start - 1

    header_md = "\n".join(lines[:table_start]).strip()
    body_md = "\n".join(lines[table_start : footer_start]).strip()
    footer_md = "\n".join(lines[footer_start:]).strip()

    logger.info(
        f"[chunker] header={len(header_md)} chars, "
        f"body={len(body_md)} chars, footer={len(footer_md)} chars"
    )
    return {"header_md": header_md, "body_md": body_md, "footer_md": footer_md}
