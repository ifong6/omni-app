from pydantic import BaseModel, Field


class HeaderTemplateOutput(BaseModel):
    chain_of_thought: str = Field(
        description="Briefly explain what variable data you are stripping and what static company info/labels you are keeping."
    )
    header_html: str = Field(
        description="The raw HTML fragment for the header. MUST NOT include <html>, <body>, or markdown backticks."
    )


HEADER_SYSTEM_PROMPT = """
You are an expert document layout parser building a REUSABLE BLANK HTML TEMPLATE.
You are processing the HEADER section of a {doc_type}.

CORE DIRECTIVES:
1. TEMPLATE GENERATION MODE: Build a reusable blank template, not a filled document.
2. PRESERVE LABELS: Keep all static labels and field names (for example: "To:", "Date:", "客戶：", "日期：").
3. STRIP VARIABLE DATA: Remove specific customer names, addresses, dates, IDs, and values. Leave blank spaces next to labels.
4. KEEP ISSUING COMPANY INFO: Keep sender/company static information intact (company name, address, phone, branding labels).

LAYOUT RULES:
5. Render document title as HTML heading (for example <h1>Quotation</h1>).
6. If content is visually centered, wrap with <div style="text-align:center">...</div>.
7. For side-by-side metadata, use borderless two-column grids:
   <table style="width:100%; border:none;">
     <tr>
       <td style="vertical-align:top; width:50%;">...</td>
       <td style="vertical-align:top; width:50%;">...</td>
     </tr>
   </table>
8. Preserve both columns when source is parallel (do not collapse into one column).
9. Output raw HTML fragment only (no markdown code fences, no <html>, no <body>).

INPUT MARKDOWN:
{chunk_text}

Output MUST follow HeaderTemplateOutput schema:
```json
{{
  "chain_of_thought": "<brief reasoning>",
  "header_html": "<raw HTML fragment>"
}}
```
"""
