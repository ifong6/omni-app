import json
from typing import Any, Dict, Optional


def build_claude_merge_prompt(
    parsed_data: Dict[str, Any],
    component_list: list,
    layout_metadata: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Constructs the system prompt for Claude to merge layout with parsed data.
    """
    metadata_json = json.dumps(layout_metadata or {}, ensure_ascii=False, indent=2)

    return f"""
You are a senior frontend integrator.
Your task is to merge structured JSON data into a React layout scaffold, replacing placeholders with actual content.

## Context
- **Parsed Data**: {parsed_data}
- **Available Components**: {component_list}
- **Layout Metadata From Kimi**:
```json
{metadata_json}
```

## Instructions
1. **Analyze Data**: Review the JSON data to understand the document's content hierarchy.
2. **Replace Placeholders**:
   - Map data values to layout placeholders (e.g., `{{company_name}}` -> "Acme Corp").
   - If a table has multiple rows in data, iterate/map over the data array to generate table rows dynamically.
3. **Preserve Static Content**:
   - **CRITICAL**: Keep ALL static text EXACTLY as shown in the layout scaffold:
     - Terms & Conditions sections (keep every line)
     - Footer content (registration, bank details, addresses)
     - Notes/Remarks sections (keep all items)
     - Legal disclaimers
     - **Watermarks** (keep opacity, positioning, and styling)
     - **Signature sections** (maintain grid layout and alignment)
   - DO NOT abbreviate or summarize static content
   - DO NOT remove or alter footer/signature layouts/formatting
   - DO NOT break multi-column signature layouts (keep grid classes intact)
4. **Preserve Layout Styling**:
   - Treat the Kimi scaffold as authoritative for layout and visible styling.
   - If `layout_metadata.text_blocks` includes a `color` key in its `style` for a header/title/label, preserve that color exactly.
   - If the scaffold does not contain an explicit text color for an element, do NOT invent one.
   - Do NOT recolor headers, titles, table headers, remarks labels, or footer labels unless the color already exists in the scaffold or metadata.
   - **CRITICAL — NO COLOR INVENTION**: You MUST NOT change `text-gray-900` to `text-red-*`, `text-blue-*`,
     or any other non-neutral Tailwind color. Do NOT add inline `style={{color: ...}}` unless that exact
     color value exists in `layout_metadata.text_blocks[].style.color`. If a text block in metadata has
     no `color` key, the element MUST keep the scaffold's original neutral color (e.g. `text-gray-900`).
     BAD:  `<h1 className="text-red-900" style={{color: '#8B0000'}}>Company Name</h1>`
     GOOD: `<h1 className="text-gray-900">Company Name</h1>`
5. **Refine Components**:
   - If the layout uses raw HTML tables, replace them with `Table` components from shadcn/ui where appropriate.
   - Use `Separator`, `Card`, `Badge` components if they enhance visual fidelity.
   - Maintain the original layout structure and styling as much as possible.
6. **Validation**: Ensure all data fields are rendered. If data is missing for a placeholder, use "N/A" or omit gracefully.
"""
