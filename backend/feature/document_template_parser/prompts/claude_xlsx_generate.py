"""
Prompt builder for generating a React JSX template from parsed Excel data.

Used in the XLSX pipeline branch (step 2 replacement) where there is no
Kimi visual scaffold to merge with.
"""
import json
from typing import Any, Dict, List


def build_xlsx_generate_prompt(
    parsed_data: Dict[str, Any],
    columns: List[str],
    sample_rows: List[Dict[str, Any]],
) -> str:
    """Build the Claude prompt for generating a table-based React component from Excel data."""

    sample_json = json.dumps(sample_rows[:3], ensure_ascii=False, indent=2)
    full_text = parsed_data.get("raw_text", "")
    raw_text_preview = full_text[:2000].rsplit('\n', 1)[0] if len(full_text) > 2000 else full_text
    metadata = parsed_data.get("metadata", {})
    row_count = metadata.get("row_count", 0)
    col_count = metadata.get("col_count", len(columns))

    return f"""You are a senior frontend developer. Generate a complete React JSX component
that renders a printable document template based on the following Excel spreadsheet data.

## Source Data Summary
- **Format**: Excel spreadsheet (.xlsx)
- **Columns** ({col_count}): {json.dumps(columns, ensure_ascii=False)}
- **Total Rows**: {row_count}
- **Sample Rows** (first 3):
```json
{sample_json}
```

## Full Content (Markdown Table)
```
{raw_text_preview}
```

## Requirements

### Component Structure
1. Export a default function component named `Template` that accepts `props` parameter.
2. Use inline styles (style={{{{ }}}} objects) — NO Tailwind, NO CSS imports.
3. Do NOT add page-level styling to the root `<div>`. The preview wrapper already
   provides the A4 paper (210mm x 297mm), white background, centering, and page padding.
   Specifically, do NOT set `maxWidth`/`width` to `210mm`, `minHeight` to `297mm`,
   `margin: '0 auto'`, `padding: '20mm'` (or similar page margins), or `backgroundColor: '#fff'`
   on the root div. Use `className="relative w-full"` and only content-level styling
   (fontFamily, fontSize, lineHeight, color).
4. Include `@media print` styles via a `<style>` tag inside the component.

### Document Layout
1. **Header Section**: Extract and display the company name, document title, and any reference numbers
   found in the data. If columns like "Company", "Invoice No", "Quotation No" etc. exist, display
   them prominently at the top.
2. **Info Section**: Display document metadata (date, customer info, reference numbers) in a
   key-value grid layout below the header.
3. **Table Section**: Render the main data as an HTML `<table>` with:
   - Column headers from the spreadsheet
   - Data rows mapped from `props.items` (or `props.data`)
   - Proper cell alignment (numbers right-aligned, text left-aligned)
   - Bottom row for totals if numeric columns exist
4. **Footer Section**: Include signature lines and any standard footer content.

### Data Binding
- Use `props.fieldName` for scalar values (company name, date, doc number, etc.)
- Use `props.items.map(...)` for table rows
- All field values should render as `<input>` elements with `readOnly` attribute and
  `style={{{{ border: 'none', background: 'transparent', width: '100%' }}}}` for ghost inputs.
- The component MUST work with the props schema — every `props.X` reference must correspond
  to a field in the schema.

### Styling Guidelines
- Use a clean, professional document style suitable for business documents.
- Table borders: `1px solid #e5e7eb` for cells, `2px solid #d1d5db` for header.
- Font: system font stack, base size 12px for body, 10px for table cells.
- Header: company name in bold, larger font (18-20px).
- Maintain adequate padding (8-12px in cells).
- Page margins: 20mm for print.

## Output Format
Populate the structured output fields:
- `merged_jsx`: The complete React JSX component code (self-contained, no markdown fences)
- `confidence`: Your confidence in the output quality (0.0 to 1.0)
- `issues`: List any data fields that could not be mapped or concerns about the generated template"""
