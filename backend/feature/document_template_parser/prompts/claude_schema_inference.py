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
- **key**: Use the Canonical Key Normalization table below when the label matches
  a common column type. For non-standard columns, derive a snake_case key from the
  label (e.g. "物料代码" → "material_code", "備註" → "remarks").
- **label**: The exact display text as it appears in the JSX.
- **type**: "string" for text, "number" for numeric values, "computed" for calculated
  values (e.g. amount = qty × price).
- **width_pct**: Extract from `w-[X%]` classes on `<th>`/`<TableHead>`. If missing,
  estimate a reasonable percentage that sums to ~100 across all columns.
- **editable**: true for user-input fields, false for computed/read-only columns
  (like row number, line total).
- **computation**: For computed columns, provide the JS expression (e.g. "quantity * unit_price").

#### Canonical Key Normalization
Regardless of the literal text or language (Chinese/English/Portuguese/etc.) of column headers,
you MUST map common column types to these standard canonical keys:

| Canonical Key   | Common Labels (any language)                                                |
|-----------------|-----------------------------------------------------------------------------|
| `description`   | 內容, 項目, 描述, Description, Items, Content, Work performed, 品名, 摘要   |
| `quantity`      | 數量, 份數, Qty, Quantity, Hours, 数量                                       |
| `unit`          | 單位, Unit, UOM, 单位                                                       |
| `unit_price`    | 單價, Unit Price, Rate, Price, 单价                                          |
| `amount`        | 小計, 金額, Subtotal, Amount, Total, Line Total, 合計, 金额                  |

If a column header matches any of these common labels (case-insensitive, any language),
use the canonical key from the left column. For example:
- Header "內容" → key must be `description` (NOT `content`)
- Header "數量" → key must be `quantity` (NOT `count` or `number`)
- Header "單價" → key must be `unit_price` (NOT `price`)

The `label` field should still contain the original display text as-is.
Only the `key` field must use the canonical name.

For columns that do NOT match any canonical key, derive a snake_case key from the label as before.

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
- Add an `id` field with a placeholder string: `"id": "{{item_id}}"`
- Text fields get `"{{key_name}}"` placeholder markers
- Number fields get `0`
- Do NOT include a `sequence_number` or `line_number` field — line numbers are derived from the array index at render time
This becomes the template for new rows in the interactive table.

### 5. CURRENCY FORMAT
Scan the JSX for currency symbols or formatting functions. Extract:
- `currency_symbol`: The symbol used (e.g. "$", "MOP$", "HK$", "¥", "€")
- `currency_locale`: The locale for number formatting (e.g. "en-US", "zh-HK", "pt-MO")
If no explicit currency is found, default to "$" and "en-US".

### 6. EXTERNAL COMPONENTS
Scan the JSX for external component references that are NOT defined in the template itself:
- `SignatureField` — interactive signature pad component
- `LogoUploader` — logo upload/display component
Report as a list of component name strings. If none found, return an empty list.
"""

OUTPUT_FORMAT = """
## Output Format
Return a JSON object with:
- `document_type`: Confirmed document type string
- `columns`: Ordered list of column objects (key, label, type, width_pct, editable, computation)
- `calculation_rules`: Dict mapping summary field names to rule descriptions
- `extra_sections`: List of extra section identifiers (empty list if none)
- `items_default`: Default item object with placeholder values
- `currency_symbol`: Currency symbol string (e.g. "$", "MOP$", "HK$", "¥", "€")
- `currency_locale`: Locale for number formatting (e.g. "en-US", "zh-HK")
- `external_components`: List of external component names used (e.g. ["SignatureField", "LogoUploader"])
"""

EXAMPLE_QUOTATION_SCHEMA = """
## Example: Quotation Document

For a quotation with columns: No., Description, Quantity, Unit, Unit Price, Amount

Expected output:
```json
{
  "document_type": "quotation",
  "columns": [
    {"key": "line_number", "label": "No.", "type": "number", "width_pct": 8, "editable": false, "computation": null},
    {"key": "description", "label": "Description", "type": "string", "width_pct": 40, "editable": true, "computation": null},
    {"key": "quantity", "label": "Quantity", "type": "number", "width_pct": 12, "editable": true, "computation": null},
    {"key": "unit", "label": "Unit", "type": "string", "width_pct": 10, "editable": true, "computation": null},
    {"key": "unit_price", "label": "Unit Price", "type": "number", "width_pct": 15, "editable": true, "computation": null},
    {"key": "amount", "label": "Amount", "type": "computed", "width_pct": 15, "editable": false, "computation": "quantity * unit_price"}
  ],
  "calculation_rules": {
    "subtotal": "sum of all line amounts",
    "tax": "subtotal * tax_rate",
    "total": "subtotal + tax"
  },
  "extra_sections": [],
  "items_default": {
    "line_number": 0,
    "description": "{{description}}",
    "quantity": 0,
    "unit": "{{unit}}",
    "unit_price": 0,
    "amount": 0
  }
}
```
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

    # Include quotation example if document is a quotation
    sections = [
        SYSTEM_INSTRUCTION.strip(),
        EXTRACTION_RULES.strip(),
    ]

    if document_type == "quotation":
        sections.append(EXAMPLE_QUOTATION_SCHEMA.strip())

    sections.extend([
        context.strip(),
        OUTPUT_FORMAT.strip(),
    ])

    return "\n\n".join(sections)
