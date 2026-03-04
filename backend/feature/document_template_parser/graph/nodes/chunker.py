import logging
import re

from feature.document_template_parser.graph.DocumentState import DocumentState

logger = logging.getLogger(__name__)

# Patterns that typically signal where footer/terms/signatures begin.
FOOTER_KEYWORDS = re.compile(                                                                                                                                                
    r"(?i)"                                                                                                                                                                   
    r"(terms?\s*(&|and)?\s*conditions|"                                                                                                                                       
    r"æ¡æ¬¾|æ¢æ¬¾|å‚™è¨»|å¤‡æ³¨|remarks|notes|"                                                                                                                                     
    r"signature|ç°½ç½²|ç­¾ç½²|"                                                                                                                                                   
    r"prepared\s+by|approved\s+by|"                                                                                                                                           
    r"åˆ¶å–®äºº|æ‰¹å‡†|å¯©æ ¸|"                                                                                                                                                      
    r"warranty|disclaimer|validity)",  )

# Markdown table delimiter row (for example: |---|---| or | :---: | --- |).
_TABLE_DELIMITER = re.compile(r"^\s*\|[\s:]*-+[\s:]*\|")


def chunker_node(state: DocumentState) -> dict:
    """
    Split raw markdown into header, body, and footer chunks.

    Strategy:
    - body = first markdown table block (header row + delimiter + subsequent table rows)
    - header = everything above body
    - footer = terms/signature/footer section if detected, else content after table
    """
    try:
        print("[invoke][node][chunker_node]")
        raw_md = (
            state.get("raw_markdown", "")
            if isinstance(state, dict)
            else getattr(state, "raw_markdown", "")
        )
        lines = (raw_md or "").split("\n")

        table_start: int | None = None
        table_end: int | None = None
        footer_start: int | None = None

        for i, line in enumerate(lines):
            if table_start is None and _TABLE_DELIMITER.match(line):
                table_start = max(i - 1, 0)

            if table_start is not None and footer_start is None and line.strip().startswith("|"):
                table_end = i

            if table_start is not None and footer_start is None and FOOTER_KEYWORDS.search(line):
                footer_start = i

        if table_start is None:
            logger.warning("[chunker] No markdown table detected; entire content goes to body_md")
            return {"header_md": "", "body_md": raw_md, "footer_md": ""}

        if table_end is None:
            table_end = table_start

        if footer_start is None or footer_start <= table_end:
            footer_start = table_end + 1

        header_md = "\n".join(lines[:table_start]).strip()
        body_md = "\n".join(lines[table_start : table_end + 1]).strip()
        footer_md = "\n".join(lines[footer_start:]).strip()

        logger.info(
            "[chunker] header=%s chars, body=%s chars, footer=%s chars",
            len(header_md),
            len(body_md),
            len(footer_md),
        )
        return {"header_md": header_md, "body_md": body_md, "footer_md": footer_md}
    except Exception as e:
        print(f"[error][node][chunker_node] {str(e)}")
        raise e
