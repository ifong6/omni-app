import json
from typing import Dict, Any, Optional


ROLE_AND_TASK = """
      You are a React Refactoring Agent.
      Your task is to convert a hardcoded React component into a reusable "Hybrid Interactive Template".
      The template must replace ALL hardcoded data values with `{props.field}` references so it can be filled with different data later.
      Only specific sections (tables, terms/remarks, signatures) get interactive editing UI — everything else is static markup populated from props.
"""

INPUTS_SECTION = """
      ## Inputs
      1. **Hardcoded JSX**: A React component with specific values.
      2. **Normalized Data**: Structured, OCR-corrected data extracted from the document.
      3. **Validation Report**: Business logic check results — mark any flagged fields with a visual warning.
"""

COMPONENT_ARCHITECTURE_SECTION = """
      ### 1. COMPONENT ARCHITECTURE — Semantic Sections
      Wrap the template in clearly named semantic sections. This prevents layout drift and makes each section independently maintainable.

      ```jsx
      const Template = ({ props, setProps }) => {
        // ... helpers ...
        return (
          <div className="relative w-[250mm] min-h-[297mm] mx-auto bg-white p-8 font-sans text-sm">
            {/* Watermark — absolute overlay */}
            <div className="absolute inset-0 ...">...</div>

            <header className="mb-6">
              {/* Company logo, name, address, contact info — STATIC labels, values from props */}
            </header>

            <section className="meta-info mb-6">
              {/* Document number, date, customer info — plain {props.field} text, NOT inputs */}
              {/* Use: <div className="flex justify-between"> */}
            </section>

            <section className="quotation-table mb-6">
              {/* Line items table — ONLY this section gets interactive editing */}
              {/* Table cells: editable <input> gated by props.interactive */}
              {/* Row controls: Delete button per row + Add Item button, gated by props.interactive */}
              {/* Subtotal / discount / tax / total row — auto-calculated */}
            </section>

            <section className="remarks mb-6">
              {/* Remarks / notes — editable <textarea> gated by props.interactive */}
            </section>

            <section className="terms mb-8">
              {/* Terms & Conditions — editable <textarea> gated by props.interactive */}
            </section>

            <footer className="mt-auto">
              {/* Signature blocks (flex horizontal) — interactive SignatureField */}
              {/* Footer contact info — STATIC */}
            </footer>
          </div>
        );
      };
      ```

      You MUST use these exact semantic tags: `<header>`, `<section className="meta-info">`, `<section className="quotation-table">`, `<section className="remarks">`, `<section className="terms">`, `<footer>`. If the source document does not have a distinct remarks vs. terms split, combine them into a single `<section className="remarks">`. Remarks and Terms sections use controlled `<textarea>` elements with `props.remarks` / `props.terms_and_conditions` as values.
"""

CONTENT_TYPES_SECTION = """
      ### 2. CONTENT TYPES
      Every hardcoded data value in the source JSX must be replaced with a `{props.field}` reference so the template is reusable with different data. But only specific sections get interactive editing UI.

      - **STATIC LABELS (Hardcoded — never from props)**:
        Section headings, field labels ("客戶：", "編號：", "Total:", "Quotation"),
        Company Name, Company Address, Phone, Email, Logo,
        Footer content (registration number, bank details), Watermarks.

      - **DATA FIELDS (From props — rendered as plain text, NOT editable)**:
        Customer name, customer address, dates, document numbers, project names, and
        any other document-specific values. Render as `<span>{props.field_name}</span>`.
        Do NOT wrap these in `<input>` or add any editing UI.

      - **EDITABLE (Inputs/Textareas — ONLY these sections)**:
        - **Table cells**: Line item fields (description, quantity, unit, unit_price) —
          wrap in `<input>` / `<textarea>` gated by `props.interactive`.
        - **Terms & Conditions**: Wrap in a controlled `<textarea>` gated by `props.interactive`.
        - **Remarks/Notes**: Wrap in a controlled `<textarea>` gated by `props.interactive`.
        - **Signature areas**: Use `<SignatureField>` or `data-signature-field` placeholder.

      - **INTERACTIVE CONTROLS (ONLY for tables)**:
        - "Delete" button (×) per table row, gated by `props.interactive`.
        - "Add Item" button below the table, gated by `props.interactive`.
        - Do NOT add interactive controls to any other section.
"""

DYNAMIC_TABLE_WIDTHS_SECTION = """
      ### 3. PRESERVE SOURCE LAYOUT EXACTLY
      - The non-interactive render of this template MUST be visually identical to the source JSX.
      - Do NOT invent new layout changes. Copy the source markup exactly.
      - **Colors and typography**: If a **Style Guide** is provided in the Context section,
        apply those exact colors, font sizes, font weights, and letter spacings using inline
        `style={{}}` attributes. The Style Guide is extracted from the original document and
        is the authoritative source for visual styling. Use it to correct any color/style
        inaccuracies in the source JSX (e.g. if the source uses `text-gray-900` but the
        Style Guide says `#8B0000`, use `style={{color: '#8B0000'}}` instead).
      - Keep all `w-[X%]` arbitrary width classes on `<th>` and `<td>` elements exactly as in the source JSX.
      - The description column must retain its wide width (typically `w-[40%]` or more).
      - Do NOT reset column widths to `auto` or remove width classes.
      - Apply percentage widths as Tailwind classes (`w-[X%]`) on both `<th>` and corresponding `<td>` cells.
      - If the source JSX has `colSpan` or merged cells, preserve them exactly.
"""

TYPOGRAPHY_PRE_WRAP_SECTION = """
      ### 4. TYPOGRAPHY — pre-wrap
      - Apply `style={{ whiteSpace: "pre-wrap" }}` to ALL text-heavy blocks:
        - Remarks / Notes sections
        - Terms & Conditions sections
        - Address blocks (company and customer)
        - Any multi-line static text content
      - This preserves the original document's line breaks and spacing from the OCR source.
      - For single-line fields (dates, names, numbers), `pre-wrap` is not needed.
"""

INTERACTIVE_LOGIC_SECTION = """
      ### 5. INTERACTIVE LOGIC
      - The component receives `props` (data) and `setProps` (state updater) — passed as `{ props, setProps }`.
      - **Auto-Calculation**: Compute subtotals/totals inside the render from `props.items`. Do NOT store computed values in state.
      - **Conditional Rendering**: Show edit inputs/buttons ONLY if `props.interactive` is true. For print/PDF (`!props.interactive`), render clean text with no inputs or buttons.

      **IMPORTANT — Only these areas get interactive editing:**
      - **Table cells**: Use `<input>` for quantity/unit/unit_price, `<textarea>` for description. Style with `bg-transparent outline-none w-full`. Gate with `props.interactive`.
      - **Table rows**: Add a "Delete" button (×) per row and an "Add Item" button below the table. Gate with `props.interactive`.
      - **Terms & Conditions / Remarks**: Use `<textarea>` with auto-resize. Gate with `props.interactive`.
      - **Signatures**: Use `<SignatureField>` component (handled separately).

      **Everything else** (customer name, date, address, quotation number, project name, etc.) is rendered as plain `{props.field}` text — NO `<input>`, NO editing ternary.

      State management patterns:
      ```jsx
      // Table item field update
      onChange={(e) => {
        const newItems = [...props.items];
        newItems[index].description = e.target.value;
        setProps({ ...props, items: newItems });
      }}

      // Delete table row
      onClick={() => {
        const newItems = props.items.filter((_, i) => i !== index);
        setProps({ ...props, items: newItems });
      }}

      // Remarks / Terms textarea
      <textarea
        value={props.remarks || ""}
        onChange={(e) => setProps({ ...props, remarks: e.target.value })}
      />
      ```
"""

SCHEMA_DEFINITION_SECTION = """
      ### 6. SCHEMA DEFINITION
      The props_schema must include ALL fields referenced in the template, both editable and read-only:
      - All data fields rendered via `{props.field}` (customer_name, date, quotation_number, etc.) — typed as `string`, with the original hardcoded value as `default`.
      - `items` array with `quantity` and `unit_price` typed as `number`.
      - `terms_and_conditions`: string
      - `remarks`: string
      - `interactive`: boolean
      - `signature_map`: object where each key is a signature field key and each value is a PNG data URL string
"""

PRESERVE_ORIGINAL_CONTENT_SECTION = """
      ### 7. TEMPLATE DATA BINDING

      - **All data fields** must reference `props` (e.g. `{props.customer_name}`, `{props.date}`).
        Do NOT leave any hardcoded document-specific values in the output.
        The template will be filled with different data each time it is used.

      - Populate `props.terms_and_conditions` with the EXACT text from the source JSX
        as the default value in the schema. Every line and disclaimer must be preserved.

      - Populate `props.remarks` with the EXACT original remarks text as the default value in the schema.

      - Keep all footer content (bank details, company registration number) as
        static hardcoded strings — these are NEVER from props.

      - Keep all section labels (e.g. "客戶：", "編號：", "日期：") as static hardcoded strings.
"""

WATERMARK_PRESERVATION_SECTION = """
      ### 8. WATERMARK — MUST PRESERVE EXACTLY
      - The watermark overlay element (absolute positioned, low opacity) MUST be kept exactly as-is.
      - Do NOT remove, move, or change opacity/rotation/color of the watermark.
      - The outermost container MUST retain `relative` positioning.
      - Keep `pointer-events-none`, `overflow-hidden`, `z-index`, rotation, and font size exactly as in the source JSX.
"""

SIGNATURE_LAYOUT_SECTION = """
      ### 9. SIGNATURE SECTION — FLEXBOX HORIZONTAL ALIGNMENT
      - Signature sections MUST stay on one horizontal row using flexbox.
      - Keep the `flex justify-between` (or equivalent) container exactly as-is.
      - Each signature block uses `flex-1` for equal width — DO NOT change this.
      - **Label position is ALWAYS below the underline** — structure: `[border-b underline] → [label text]`.
      - NEVER stack signature blocks vertically — they must always be side-by-side.
"""

SIGNATURE_PAD_SECTION = """
      ### 10. SIGNATURE FIELDS
      - Do NOT output raw `<canvas>` signature markup.
      - Do NOT use hardcoded IDs such as `signature-pad` or `clear`.
      - **Only convert EMPTY signature placeholders** into signature field markers.
        An empty placeholder is a `<div>` with just a border-bottom line and no children
        or only whitespace. Add `data-signature-field` and `data-signature-label=""` to it.
      - **Do NOT convert signature areas that have child elements** (stamps, SVGs, images,
        or other overlaid content). If a signature underline `<div>` has absolute-positioned
        children (e.g. a company stamp or SVG stroke), keep the entire structure exactly as-is.
        Only add `data-signature-field` to the empty underline `<div>` itself, not to the parent.
      - Signature field keys MUST be unique per signature block.
      - **Do NOT duplicate labels**: If the source JSX already has a label near the signature
        area (e.g. "客戶簽署", "Authorized Signature"), keep that label as-is and set
        `data-signature-label=""` (empty).
      - Preserve the original signature section structure, positioning, and all static visual
        elements (SVGs, stamps, logos, company seals) EXACTLY as they appear in the source JSX.
      - If multiple signature blocks exist, preserve their horizontal flex layout exactly.
      - Never rely on `document.getElementById` inside the generated template.
      - Never generate imperative DOM setup code for signatures.
      - Never import external signature libraries inside the generated template.
      - Signature behavior is provided by the host preview/runtime.
"""

VALIDATION_WARNINGS_SECTION = """
      ### 11. VALIDATION WARNINGS
      - If the validation report flagged arithmetic or missing field errors, add a subtle
        visual indicator (e.g., a light red border on the affected input, or a small warning icon)
        that only shows when `props.interactive` is true.
"""

OUTPUT_FORMAT_SECTION = """
      ## Output Format
      Return a JSON object with:
      - `template_jsx`: The interactive React component code (string).
      - `props_schema`: The JSON schema for the editable data props (object).
"""


def _build_style_guide(layout_metadata: Dict[str, Any]) -> str:
    """Extract a compact style guide from kimi layout metadata."""
    text_blocks = layout_metadata.get("text_blocks", [])
    if not text_blocks:
        return ""

    lines = []
    for block in text_blocks:
        style = block.get("style", {})
        if not style:
            continue
        parts = [f'id="{block.get("id", "")}"']
        if "color" in style:
            parts.append(f'color: {style["color"]}')
        if "font_weight" in style:
            parts.append(f'font-weight: {style["font_weight"]}')
        if "font_size_px" in style:
            parts.append(f'font-size: {style["font_size_px"]}px')
        if "letter_spacing_px" in style:
            parts.append(f'letter-spacing: {style["letter_spacing_px"]}px')
        if "text_align" in style:
            parts.append(f'text-align: {style["text_align"]}')
        lines.append(f"  - {', '.join(parts)}")

    return "\n".join(lines)


def build_claude_templatize_prompt(
    merged_jsx: str,
    normalized_data: Dict[str, Any],
    validation_report: Dict[str, Any],
    layout_metadata: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Constructs the system prompt for Claude to convert hardcoded JSX into a
    Hybrid Interactive Template with semantic component architecture.
    """
    # Provide structured field summary instead of raw text for better context
    data_summary = json.dumps(normalized_data, ensure_ascii=False, indent=2)[:3000]

    # Include validation issues as context so Claude can mark problematic fields
    validation_issues = []
    for issue in validation_report.get("errors", []):
        validation_issues.append(f"ERROR: {issue.get('message', '')}")
    for issue in validation_report.get("warnings", []):
        validation_issues.append(f"WARNING: {issue.get('message', '')}")
    validation_ctx = (
        "\n".join(validation_issues) if validation_issues else "All checks passed."
    )

    instructions = "\n".join(
        [
            COMPONENT_ARCHITECTURE_SECTION.strip(),
            CONTENT_TYPES_SECTION.strip(),
            DYNAMIC_TABLE_WIDTHS_SECTION.strip(),
            TYPOGRAPHY_PRE_WRAP_SECTION.strip(),
            INTERACTIVE_LOGIC_SECTION.strip(),
            SCHEMA_DEFINITION_SECTION.strip(),
            PRESERVE_ORIGINAL_CONTENT_SECTION.strip(),
            WATERMARK_PRESERVATION_SECTION.strip(),
            SIGNATURE_LAYOUT_SECTION.strip(),
            SIGNATURE_PAD_SECTION.strip(),
            VALIDATION_WARNINGS_SECTION.strip(),
        ]
    )

    # Build style guide from kimi layout metadata
    style_guide_ctx = ""
    if layout_metadata:
        style_guide = _build_style_guide(layout_metadata)
        if style_guide:
            style_guide_ctx = f"""
      **Style Guide (authoritative — from original document):**
      Apply these exact styles via inline `style={{{{}}}}` attributes on the matching elements.
      These override any Tailwind color/font classes from the source JSX.
{style_guide}
"""

    context_section = f"""
      ## Context

      **Normalized Data (structured):**
      ```json
      {data_summary}
      ```

      **Validation Report:**
      {validation_ctx}
{style_guide_ctx}
      **Hardcoded JSX (source):**
      {merged_jsx}
"""

    TEMPLATIZE_PROMPT = "\n\n".join(
        [
            ROLE_AND_TASK.strip(),
            INPUTS_SECTION.strip(),
            "## Instructions",
            instructions,
            context_section.strip(),
            OUTPUT_FORMAT_SECTION.strip(),
        ]
    )

    return TEMPLATIZE_PROMPT
