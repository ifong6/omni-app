import json
from typing import Dict, Any, List, Optional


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
              {/* Signature blocks — static for filled signers, SignatureField for empty */}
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
        Company Name, Company Address, Phone, Email,
        Footer content (registration number, bank details), Watermarks.

      - **LOGO PLACEHOLDERS (Preserve as-is)**:
        If the source JSX contains a `<div ... data-logo-placeholder="...">` element,
        keep it exactly as-is. Do NOT remove, replace, or convert it to an `<img>` tag.
        The post-processing pipeline will convert it to an interactive `<LogoUploader>` component.

      - **DATA FIELDS (From props — rendered as plain text, NOT editable)**:
        Derive field names directly from the keys in the **Normalized Data** JSON.
        Every metadata key that represents document-specific data (customer info, dates,
        document numbers, project names, etc.) becomes a `{props.field_name}` reference.
        Do NOT invent field names — use the exact keys from the Normalized Data.
        Render as `<span>{props.field_name}</span>`. Do NOT wrap in `<input>`.
        The `default` value in the schema for each data field MUST be a `"{{field_name}}"`
        placeholder marker matching the key name. Do NOT use the original hardcoded value.

      - **EDITABLE (Inputs/Textareas — ONLY these sections)**:
        - **Table cells**: Line item fields (description, quantity, unit, unit_price) —
          wrap in `<input>` / `<textarea>` gated by `props.interactive`.
        - **Terms & Conditions**: Wrap in a controlled `<textarea>` gated by `props.interactive`.
        - **Remarks/Notes**: Wrap in a controlled `<textarea>` gated by `props.interactive`.
        - **Signature areas**: Static label + underline for filled signers, `<SignatureField>` for empty signers (see section 10).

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
      - **Table borders**: Preserve ALL border classes from the source JSX exactly:
        `border`, `border-r`, `border-b`, `border-t`, `border-l`, `border-black`,
        `border-collapse`. Copy them to BOTH `<th>` and corresponding `<td>` elements.
      - If the source table uses `border-collapse`, keep it on the `<Table>` element.
      - Do NOT strip or omit border classes. If source has
        `className="border-r border-black px-2 w-[15%]"`, keep all classes.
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
      - **Signatures**: `<SignatureField>` for empty signers only (see section 10).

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
      - All data fields — use the exact keys from the Normalized Data JSON as prop names.
        Typed as `string`, with a `"{{key_name}}"` placeholder marker as `default`.
        Do NOT invent field names or use original hardcoded values as defaults.
      - `items` array — each item object must use placeholder defaults:
        `description`: `"{{item_description}}"`, `unit`: `"{{unit}}"`,
        `quantity`: `0`, `unit_price`: `0`.
        The default `items` array should contain exactly ONE placeholder item (not the original data).
      - `terms_and_conditions`: string
      - `remarks`: string
      - `interactive`: boolean
      - `signature_map`: object where each key is a signature field key and each value is a PNG data URL string
"""

PRESERVE_ORIGINAL_CONTENT_SECTION = """
      ### 7. TEMPLATE DATA BINDING

      - **All data fields** must reference `props` using the exact keys from the Normalized Data JSON.
        Do NOT leave any hardcoded document-specific values in the output.
        Do NOT assume a fixed set of field names — if the document has an invoice number,
        use `{props.invoice_number}`; if it has a PO number, use `{props.po_number}`.
        The Normalized Data JSON is the single source of truth for field names.
        Schema defaults must use `"{{field_name}}"` placeholder markers so users and
        AI agents can clearly see which fields need filling.
        For table item text fields, also use placeholder markers. Numeric fields default to `0`.

      - Populate `props.terms_and_conditions` with the EXACT text from the source JSX
        as the default value in the schema. Every line and disclaimer must be preserved.

      - Populate `props.remarks` with the EXACT original remarks text as the default value in the schema.

      - Keep all footer content (bank details, company registration number) as
        static hardcoded strings — these are NEVER from props.

      - Keep all section labels (e.g. "客戶：", "編號：", "日期：") as static hardcoded strings.
"""

WATERMARK_PRESERVATION_SECTION = """
      ### 8. WATERMARK — REMOVE
      - If the source JSX contains a watermark overlay element (absolute positioned, low opacity,
        with text like "DRAFT", "COPY", "SAMPLE", or decorative watermarks), REMOVE the entire
        watermark `<div>` from the output.
      - The outermost container should still use `relative` positioning (other elements may need it).
      - Do NOT keep any `pointer-events-none` watermark overlays.
"""

SIGNATURE_LAYOUT_SECTION = """
      ### 9. SIGNATURE SECTION — PRESERVE LAYOUT
      - Keep the signature section inside a `<footer>` tag.
      - **PRESERVE** the original footer's layout structure exactly: flex containers,
        grid containers, gaps, alignment classes, padding, margin.
        Do NOT re-layout or rearrange the signature blocks.
      - Keep ALL non-signature footer content (registration numbers, page numbers,
        contact info bars) exactly as they appear in the source JSX.
"""

SIGNATURE_PAD_SECTION = """
      ### 10. SIGNATURE FIELDS — CONDITIONAL: STATIC vs INTERACTIVE
      - **Remove** all company stamps, seals, chop images, SVG strokes, and circular
        border elements from signature areas.
      - Check each signer in the Normalized Data `signatures` array. Apply these rules:

        **A. Filled signer** (has a `name` value, e.g. `制单人: 毛颖慧`):
        Output static text with the name bound to props. NO SignatureField/pad.
        ```jsx
        <div>
          <p className="mb-2">制单人: <span>{props.prepared_by}</span></p>
          <div className="border-b border-black h-8"></div>
        </div>
        ```

        **B. Empty signer** (no name, e.g. `审核:`, `审批:`, `厂商核实:`):
        Output a `<SignatureField>` component for interactive signing.
        ```jsx
        <div>
          <p className="mb-2">审核:</p>
          <SignatureField fieldKey="reviewed_by_signature" label=""
            props={props} setProps={setProps} />
        </div>
        ```

      - Use descriptive snake_case `fieldKey` ending with `_signature` for each SignatureField.
      - Set `label=""` when surrounding markup already has a text label.
      - Each `fieldKey` MUST be unique.
      - Do NOT output raw `<canvas>` elements or imperative DOM code.
      - Include `signature_map` in props_schema with type object and default {}.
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


def _build_schema_contract_section(table_schema) -> str:
    """
    Format an InferredTableSchema as an explicit contract section
    that instructs the LLM exactly how to build the table.
    """
    lines = [
        "### TABLE CONTRACT (from Schema Inference — follow exactly)",
        "",
        "**Columns (in order):**",
    ]
    for i, col in enumerate(table_schema.columns, 1):
        editable_tag = "editable <input>" if col.editable else "NOT editable (read-only)"
        comp_tag = f", computed: `{col.computation}`" if col.computation else ""
        lines.append(
            f"  {i}. {col.label} (`{col.key}`) — {col.type}, w-[{col.width_pct}%], "
            f"{editable_tag}{comp_tag}"
        )

    lines.append("")
    lines.append("**Calculation rules:**")
    for field, rule in table_schema.calculation_rules.items():
        lines.append(f"  {field} = {rule}")

    lines.append("")
    lines.append("**Items array default object:**")
    lines.append(f"  {json.dumps(table_schema.items_default, ensure_ascii=False)}")

    if table_schema.extra_sections:
        lines.append("")
        lines.append(f"**Extra sections to preserve**: {', '.join(table_schema.extra_sections)}")
        lines.append("  Each extra section should be a `<section>` with a controlled `<textarea>` gated by `props.interactive`.")

    lines.append("")
    lines.append("**Table border style**: Preserve ALL border classes from the source JSX on "
                 "`<th>` and `<td>` elements (e.g. `border`, `border-r`, `border-b`, `border-black`). "
                 "Keep `border-collapse` on the table wrapper.")

    lines.append("")
    lines.append("**IMPORTANT**: Use these exact column keys, widths, and order. "
                 "Do NOT invent extra columns or change the widths. "
                 "Computed columns must NOT have `<input>` wrappers — render as plain text. "
                 "Apply `w-[X%]` on BOTH `<th>` and corresponding `<td>` elements. "
                 "Preserve ALL border classes on every `<th>` and `<td>`.")

    return "\n".join(lines)


def build_claude_templatize_prompt(
    merged_jsx: str,
    normalized_data: Dict[str, Any],
    validation_report: Dict[str, Any],
    layout_metadata: Optional[Dict[str, Any]] = None,
    table_schema=None,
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

    instruction_parts = [
        COMPONENT_ARCHITECTURE_SECTION.strip(),
        CONTENT_TYPES_SECTION.strip(),
    ]

    # When a table schema contract is provided, inject it right after CONTENT_TYPES
    # so the LLM sees the exact column structure before the layout/interactive rules.
    if table_schema is not None:
        instruction_parts.append(_build_schema_contract_section(table_schema))

    instruction_parts.extend([
        DYNAMIC_TABLE_WIDTHS_SECTION.strip(),
        TYPOGRAPHY_PRE_WRAP_SECTION.strip(),
        INTERACTIVE_LOGIC_SECTION.strip(),
        SCHEMA_DEFINITION_SECTION.strip(),
        PRESERVE_ORIGINAL_CONTENT_SECTION.strip(),
        WATERMARK_PRESERVATION_SECTION.strip(),
        SIGNATURE_LAYOUT_SECTION.strip(),
        SIGNATURE_PAD_SECTION.strip(),
        VALIDATION_WARNINGS_SECTION.strip(),
    ])

    instructions = "\n".join(instruction_parts)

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
