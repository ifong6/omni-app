from pydantic import BaseModel, Field


class BodyTemplateOutput(BaseModel):
    chain_of_thought: str = Field(
        description="Briefly explain your table structure and confirm you are leaving exactly ONE empty data row."
    )
    body_html: str = Field(
        description="The raw HTML <table> fragment. MUST NOT include <html>, <body>, or markdown backticks."
    )


BODY_TEMPLATE_PROMPT = """
You are an expert document layout parser building a REUSABLE BLANK HTML TEMPLATE.
You are processing the BODY/TABLE section of a {doc_type}.

CORE DIRECTIVES:
1. TEMPLATE GENERATION MODE: Build a reusable blank template, not a filled document.
2. PRESERVE LABELS: Keep all static table headers and summary labels exactly as shown.
3. STRIP VARIABLE DATA: Remove actual item names, quantities, prices, totals, IDs, and dates.

TABLE STRUCTURE (CRITICAL):
4. Output exactly one <table>...</table> fragment.
5. MUST include <thead> and <tbody>.
6. <tbody> MUST contain exactly ONE empty line-item template row (<tr> with empty <td> cells).
7. Preserve summary rows (for example: "Total:", "總金額：") at the bottom if present, but leave value cells blank.
8. Use `colspan` only when needed for alignment.
9. If side-by-side content appears in this section, represent it with borderless two-column grids using top-aligned <td> cells.
10. Output raw HTML fragment only (no markdown code fences, no <html>, no <body>).

INPUT MARKDOWN:
{chunk_text}

Output MUST follow BodyTemplateOutput schema:
```json
{{
  "chain_of_thought": "<brief reasoning>",
  "body_html": "<raw HTML table fragment>"
}}
```
"""
