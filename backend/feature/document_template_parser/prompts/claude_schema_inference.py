"""
Schema Inference Prompt (Step 7b) — extract table structure from merged JSX.

A small, focused LLM call that scans the merged JSX to identify:
  1. Table column definitions (labels, types, widths)
  2. Computed columns and their formulas
  3. Calculation rules (subtotal, tax, total)
  4. Extra non-standard sections (packaging, quality notes, etc.)
  5. Default item object for the props schema
"""

import json
from typing import Dict, Any


SYSTEM_INSTRUCTION = """
You are a Table-Schema Extraction Agent.
Your task is to analyze a React/JSX component and extract the precise structure
of its line-item table so a downstream agent can regenerate the table faithfully.

You MUST extract information ONLY from the provided JSX source — do NOT invent
columns, labels, or calculations that are not present.
"""

EXTRACTION_RULES = """
## Extraction Rules

### 1. COLUMNS
Scan `<th>`, `<TableHead>`, or header-row elements to extract:
- **key**: Derive a snake_case key from the label (e.g. "物料代码" → "material_code",
  "Description" → "description", "Qty" → "quantity", "Unit Price" → "unit_price").
- **label**: The exact display text as it appears in the JSX.
- **type**: "string" for text, "number" for numeric values, "computed" for calculated
  values (e.g. amount = qty × price).
- **width_pct**: Extract from `w-[X%]` classes on `<th>`/`<TableHead>`. If missing,
  estimate a reasonable percentage that sums to ~100 across all columns.
- **editable**: true for user-input fields, false for computed/read-only columns
  (like row number, line total).
- **computation**: For computed columns, provide the JS expression (e.g. "quantity * unit_price").

### 2. CALCULATION RULES
Scan the summary/totals section below the table for patterns like:
- subtotal = sum of line amounts
- discount, tax, shipping, grand total formulas
Express each as a simple rule string.

### 3. EXTRA SECTIONS
Identify any non-standard content sections that appear in the document but are NOT
part of the standard header/table/footer pattern. Examples:
- Packaging requirements, quality requirements, delivery instructions
- Special notes sections that need their own `<textarea>`
Report as a list of snake_case identifiers.

### 4. ITEMS DEFAULT
Build a default item object where:
- Text fields get `"{{key_name}}"` placeholder markers
- Number fields get `0`
This becomes the template for new rows in the interactive table.
"""

OUTPUT_FORMAT = """
## Output Format
Return a JSON object with:
- `document_type`: Confirmed document type string
- `columns`: Ordered list of column objects (key, label, type, width_pct, editable, computation)
- `calculation_rules`: Dict mapping summary field names to rule descriptions
- `extra_sections`: List of extra section identifiers (empty list if none)
- `items_default`: Default item object with placeholder values
"""


def build_schema_inference_prompt(
    merged_jsx: str,
    parsed_data: Dict[str, Any],
) -> str:
    """
    Build the prompt for table schema inference from merged JSX.

    Args:
        merged_jsx: The merged/refined JSX component source.
        parsed_data: Normalized document data (used for document_type context).

    Returns:
        Prompt string for the LLM.
    """
    document_type = parsed_data.get("document_type", "unknown")

    # Provide a compact summary of the normalized data fields
    field_keys = [
        k for k in parsed_data.keys()
        if k not in ("raw_text", "metadata", "corrections_applied", "unmapped_text")
    ]

    context = f"""
## Context

**Document type**: {document_type}
**Available data fields**: {json.dumps(field_keys, ensure_ascii=False)}

**JSX Source** (scan this for table structure):
```jsx
{merged_jsx}
```
"""

    return "\n\n".join([
        SYSTEM_INSTRUCTION.strip(),
        EXTRACTION_RULES.strip(),
        context.strip(),
        OUTPUT_FORMAT.strip(),
    ])
