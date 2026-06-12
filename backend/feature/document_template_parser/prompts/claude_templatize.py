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
          <div className="relative w-full font-sans text-sm pb-20">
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

            <footer className="mt-8 pt-4">
              {/* Signature blocks — static for filled signers, SignatureField for empty */}
              {/* Footer contact info — STATIC */}
            </footer>
          </div>
        );
      };
      ```

      You MUST use these exact semantic tags: `<header>`, `<section className="meta-info">`, `<section className="quotation-table">`, `<section className="remarks">`, `<section className="terms">`, `<footer>`. If the source document does not have a distinct remarks vs. terms split, combine them into a single `<section className="remarks">`. Remarks and Terms sections use controlled `<textarea>` elements with `props.remarks` / `props.terms_and_conditions` as values.

      **Root container — NO page-level styling**: The root `<div>` MUST use `className="relative w-full font-sans text-sm pb-20"` and nothing more for sizing. Do NOT add page-level styling such as `maxWidth: '210mm'`, `width: '210mm'`, `minHeight: '297mm'`, `margin: '0 auto'`, `padding: '20mm'` (or other page margins), or `backgroundColor: '#fff'` to the root div. The preview wrapper already provides the A4 paper, white background, centering, and page padding — adding them here causes double-padding and inconsistent scaling.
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

        **IMPORTANT EXCEPTION**: The `remarks` and `terms_and_conditions` fields are
        treated specially — they must preserve their original text content as default
        values in the schema. Do NOT use placeholder markers for these fields.

        For most data fields (customer_name, date, address, etc.):
        - Render as ghost inputs (see Interactive Logic section).
        - The `default` value in the schema MUST be a `"{{field_name}}"` placeholder
          marker matching the key name. Do NOT use the original hardcoded value.
        - The `"{{field_name}}"` placeholder is required so the downstream agent
          knows which fields still need user-supplied data at fill-time.

        **EXCEPTION — Document number fields** (quotation_number, invoice_number,
        po_number, receipt_number, reference_number, or any field ending in
        `_number` or `_no`):
        - Do NOT use a `"{{field_name}}"` placeholder for these fields.
        - The `default` value in the schema should use the ORIGINAL number or
          serial number from the source document (e.g. `"Q-JCP-25-43-1/A3D"`).
        - If a NUMBERING PATTERN OVERRIDE section is provided below, use that
          pattern as the `default` value instead of the original sample value.
        - This preserves the numbering format in the template for future documents.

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
      - **Colors, typography, and alignment**: If a **Style Guide** is provided in the Context section,
        apply those exact colors, font sizes, font weights, letter spacings, and text-align values
        using inline `style={{}}` attributes. The Style Guide is extracted from the original document
        and is the authoritative source for visual styling. Use it to correct any color/style/alignment
        inaccuracies in the source JSX (e.g. if the source uses `text-gray-900` but the Style Guide
        says `#8B0000`, use `style={{color: '#8B0000'}}` instead; if the Style Guide says
        `text-align: center`, apply `text-center` or `style={{textAlign: 'center'}}` on that element).
      - Keep all `w-[X%]` arbitrary width classes on `<th>` and `<td>` elements exactly as in the source JSX.
      - The description column must retain its wide width (typically `w-[40%]` or more).
      - Do NOT reset column widths to `auto` or remove width classes.
      - Apply percentage widths as Tailwind classes (`w-[X%]`) on both `<th>` and corresponding `<td>` cells.
      - If the source JSX has `colSpan` or merged cells, preserve them exactly.
      - **Root font-weight**: Do NOT apply `font-bold` or `font-semibold` to the outermost
        `<div>` container. Font-weight must be set per-element: bold for headers/labels,
        normal (400) for body text, table data, and input fields. If the source JSX has
        `font-semibold` on the root wrapper, remove it and apply bold only where needed.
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

      **Header label wrapping prevention:**
      - Field labels in the document header area (e.g. "客戶：", "編號：", "地址：", "日期：",
        "Attention:", "Date:", "Ref No.:") MUST have `style={{ whiteSpace: 'nowrap' }}`
        to prevent Chinese or short label text from wrapping character-by-character.
      - Label + value pairs in the header/meta-info section should use `display: flex`
        layout. The label element must have `flexShrink: 0` and `whiteSpace: 'nowrap'`
        so it never wraps or collapses. Example:
        ```jsx
        <div style={{ display: 'flex' }}>
          <span style={{ whiteSpace: 'nowrap', flexShrink: 0 }}>客戶：</span>
          <span>{props.customer_name}</span>
        </div>
        ```
"""

INTERACTIVE_LOGIC_SECTION = """
      ### 5. INTERACTIVE LOGIC
      - The component receives `props` (data) and `setProps` (state updater) — passed as `{ props, setProps }`.
      - **Auto-Calculation**: Compute subtotals/totals inside the render from `props.items`. Do NOT store computed values in state.

      **Data fields (customer_name, date, quotation_number, etc.)**:
      Always render as `<input>` elements styled to look like plain text. Do NOT
      use `props.interactive` ternary for data fields.

      ```jsx
      <input
        value={props.customer_name}
        onChange={(e) => setProps(prev => ({ ...prev, customer_name: e.target.value }))}
        className="bg-transparent border-none outline-none w-full
                   focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
        style={{ font: 'inherit', color: 'inherit', padding: 0 }}
      />
      ```

      **Table cells (quantity, unit, unit_price, description)**:
      Same ghost-input pattern. For `<textarea>` descriptions, use
      `rows={Math.max(1, (item.description || '').split('\\n').length)}` for auto-height.

      **Terms & Conditions / Remarks**:
      Use `<textarea>` with auto-resize. NO `props.interactive` gate.

      **Controls that STILL use `props.interactive` gate:**
      - Table row Add/Delete buttons (structural changes, not data edits)
      - `<SignatureField>` canvas activation
      - Any destructive or structural UI action

      **print / PDF output**: The `@media print` CSS in the preview will hide
      focus rings and borders, producing clean static output.

      State management patterns (ALWAYS use functional updater to avoid stale closures):
      ```jsx
      // Table item field update — functional updater + immutable spread
      onChange={(e) => {
        const val = e.target.value;
        setProps(prev => ({
          ...prev,
          items: prev.items.map((item, i) =>
            i === index ? { ...item, description: val } : item
          ),
        }));
      }}

      // Delete table row
      onClick={() => {
        setProps(prev => ({
          ...prev,
          items: prev.items.filter((_, i) => i !== index),
        }));
      }}

      // Remarks / Terms textarea
      <textarea
        value={props.remarks || ""}
        onChange={(e) => setProps(prev => ({ ...prev, remarks: e.target.value }))}
      />
      ```

      **IMPORTANT**: Always use `setProps(prev => ({ ...prev, ... }))` — never
      `setProps({ ...props, ... })`. The functional form prevents stale closure
      bugs when multiple updates fire in rapid succession.

      **Stable row keys**:
      Use a unique `id` field on each item for React `key` prop, NOT the array index.
      The `addItem` function must generate a unique ID:
      ```jsx
      const addItem = () => {
        setProps(prev => ({
          ...prev,
          items: [...prev.items, {
            id: Date.now().toString(),
            description: '{{description}}',
            quantity: 1,
            unit: '{{unit}}',
            unit_price: 0,
          }],
        }));
      };
      ```
      In the table body: `{props.items.map((item, index) => (<tr key={item.id || index}>...`

      For the sequence/line number column, render from the array index:
      `<td>{index + 1}</td>` — do NOT store a `sequence_number` field on items.
"""

SCHEMA_DEFINITION_SECTION = """
      ### 6. SCHEMA DEFINITION
      The props_schema must include ALL fields referenced in the template, both editable and read-only:
      - All data fields — use the exact keys from the Normalized Data JSON as prop names.
        Typed as `string`, with a `"{{field_name}}"` placeholder as `default`.
        This placeholder indicates the field requires user-supplied data at fill-time.
        Do NOT use the original hardcoded value from the document.
      - **EXCEPTION — Document number fields** (`*_number`, `*_no`): Use the detected
        numbering pattern (if a NUMBERING PATTERN OVERRIDE section is provided below)
        or the original sample value as default.
      - **EXCEPTION — `remarks` and `terms_and_conditions`**: Preserve the original text
        content as default (see section 7 for details).
      - **EXCEPTION — Filled company signer names**: Company-side signer names are
        fixed — the same person typically signs every document of this type. If a
        signer in the source JSX has a visible name (e.g. `<span>TAI WAI KIT</span>`),
        keep that original name as the schema `default` value
        (e.g. `"default": "TAI WAI KIT"`), NOT a `"{{field_name}}"` placeholder.
        Customer-side signer names (blank or absent in the source) MUST still use
        `"{{field_name}}"` placeholders because the customer changes per document.
        All signature DATE fields always use `"{{field_name}}"` placeholders
        regardless of which side they belong to.
      - `items` array — each item object must use `{{field_name}}` placeholders as defaults:
        `description`: `"{{description}}"`, `unit`: `"{{unit}}"`,
        `quantity`: 0, `unit_price`: 0.
        The default `items` array should contain exactly ONE item with these placeholder defaults.
      - `interactive`: boolean, default false
      - `signature_map`: object where each key is a signature field key and each value is a PNG data URL string
"""

PRESERVE_ORIGINAL_CONTENT_SECTION = """
      ### 7. TEMPLATE DATA BINDING

      - **All data fields** must reference `props` using the exact keys from the Normalized Data JSON.
        Do NOT leave any hardcoded document-specific values in the output.
        Do NOT assume a fixed set of field names — if the document has an invoice number,
        use `{props.invoice_number}`; if it has a PO number, use `{props.po_number}`.
        The Normalized Data JSON is the single source of truth for field names.
        Schema defaults for data fields must use `"{{field_name}}"` placeholders,
        NOT original document values. The only exceptions are document number fields,
        `remarks`, and `terms_and_conditions` (see sections 2 and 6).

      - **CRITICAL — Preserve original long-form text content**:

        The `terms_and_conditions` and `remarks` fields are SPECIAL. These fields must
        preserve the EXACT original text content from the source document.

        In the props_schema, set:
        - `"remarks": { "type": "string", "default": "<exact original remarks text>" }`
        - `"terms_and_conditions": { "type": "string", "default": "<exact original T&C text>" }`

        Do NOT use placeholder markers like `"{{remarks}}"` or `"{{terms_and_conditions}}"`.
        Copy every line, every disclaimer, every formatting character from the source JSX
        into the schema's default value. This is critical for preserving legal disclaimers
        and important document content.

        Example:
        ```json
        {
          "remarks": {
            "type": "string",
            "default": "1. 交貨期：收到訂單後 30 個工作天\n2. 付款條件：貨到付款\n3. 備註說明內容..."
          }
        }
        ```

      - **CRITICAL — Render remarks from props, not hardcoded HTML**:
        In the non-interactive render, display remarks as:
        `<div style={{ whiteSpace: "pre-wrap" }}>{props.remarks}</div>`
        Do NOT hardcode remarks content as `<ol><li>...</li></ol>` or any other
        static HTML structure. The remarks text is stored in `props.remarks` and
        the `pre-wrap` style preserves line breaks and numbering from the original.
        The only time remarks content appears as static text is in the schema's
        `default` value.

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
      - **Layout IDs for visual editor**: Add `data-layout-id` attributes to every
        direct child element in the signature footer section. These IDs are used by
        the Step 7.9 visual layout editor to apply position adjustments:
        - `data-layout-id="{role}_label"` on the label text wrapper (e.g. "customer_label")
        - `data-layout-id="{field_key}"` on the SignatureField wrapper (e.g. "customer_signature")
        - `data-layout-id="{role}_line"` on the underline div
        - `data-layout-id="{role}_name"` on the printed name line
        - `data-layout-id="{role}_date"` on the date line
        - `data-layout-id="footer_contact"` on the footer contact bar

        These IDs MUST be present. The layout editor will not function without them.

      **Footer visibility**: The footer section (contact info, registration numbers)
      MUST always be fully visible and never clipped by the signature area.
      - The outermost `<div>` container MUST have `pb-20` bottom padding.
      - The `<footer>` tag should use `mt-8 pt-4` for spacing, NOT `mt-auto`
        (which only works in flex containers).
      - Do NOT use `absolute` or `fixed` positioning on the signature section or
        footer contact bars — keep them in normal document flow so the footer
        naturally follows below the signature area.
      - If the source JSX has `fixed bottom-0 left-0 right-0` on a footer contact
        bar, convert it to normal document flow with `mt-8` margin instead.
      - For multi-item contact lines (address, phone, email), prefer
        `flex justify-center gap-8` over `justify-between` (which spreads items
        edge-to-edge and doesn't match typical document footer spacing).
      - If the signature section has a fixed height (e.g. `h-32`, `min-h-[200px]`),
        keep it reasonable (max `h-24` for signature pads).
"""

SIGNATURE_PAD_SECTION = """
      ### 10. SIGNATURE FIELDS — CONDITIONAL: STATIC vs INTERACTIVE
      - **Remove** all company stamps, seals, chop images, SVG strokes, and circular
        border elements from signature areas.
      - **CRITICAL**: Every signature label in the source document MUST have a
        corresponding <SignatureField> component or static name binding. Do NOT
        leave signature labels as decorative text without functionality.
      - Check each signer in the Normalized Data `signatures` array. Apply these rules:

        **A. Filled signer** (has a `name` value, e.g. `制单人: 毛颖慧`):
        The name is a fixed company representative — the same person typically signs
        every document. Render the name as an editable ghost input (not static text)
        so it can be changed when a new manager or signer takes over.
        NO SignatureField/pad — the company side does not need a drawn signature.
        ```jsx
        <div>
          <p className="mb-2">制单人:</p>
          <input
            value={props.prepared_by}
            onChange={(e) => setProps(prev => ({ ...prev, prepared_by: e.target.value }))}
            className="bg-transparent border-none outline-none w-full
                       focus:border-b focus:border-blue-300 focus:bg-blue-50/30"
            style={{ font: 'inherit', color: 'inherit', padding: 0 }}
          />
          <div className="border-b border-black h-8"></div>
        </div>
        ```
        In the schema, set the default to the ORIGINAL name value from the source
        document (e.g. `"default": "毛颖慧"`). Do NOT use a `"{{field_name}}"` placeholder.
        For the DATE field next to the signer, still use `"{{field_name}}"` placeholder.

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

RECEIPT_HINTS_SECTION = """
      ### RECEIPT-SPECIFIC RULES
      This document is a **Receipt (收據)** — a payment confirmation, NOT an invoice or quotation.

      **Structure**: Receipts are simple key-value forms. Do NOT generate an items table
      with add/delete row controls. Instead, use labeled field rows (label + value pairs).

      Expected fields (derive actual keys from the Normalized Data JSON):
      - `receipt_date` or `date` — date of receipt
      - `received_from` or `customer_name` — payer name / company
      - `amount_text` — amount written in Chinese characters (e.g. 澳門幣伍仟叁佰圓整)
      - `amount` — numeric currency amount (e.g. 5300.00)
      - `payment_for` — description of what the payment covers (may include invoice reference)
      - `invoice_reference` — related invoice number if present
      - `payment_bank` — bank used for payment
      - `cheque_number` or `transfer_number` — cheque or bank transfer reference number

      **Layout rules**:
      - **Preserve the source JSX layout and alignment exactly.** Do not restructure the
        receipt layout. If the source centers content, keep it centered. If it uses specific
        spacing or indentation, preserve that.
      - If the source has a **dual-copy layout** (two identical receipt forms on one page,
        e.g. company copy on top + customer copy on bottom), **preserve BOTH copies**
        in the template. Both copies use the same `{props.field}` references so they
        display identical data. This layout is intentional — users print and cut the
        page to give one copy to the customer and keep one for company records.
        Add a subtle dashed separator line between the two copies (e.g.
        `<div className="border-t border-dashed border-gray-300 my-4"></div>`).
      - `amount_text` (Chinese character amount) is a display field — keep it as a prop
        but it is not interactively editable (render as ghost input like other data fields).
      - Do NOT add "Add Item" or "Delete" row buttons — receipts have no line-item table.
      - Signature fields: If the source document has signature areas, use `<SignatureField>`
        as described in the signature sections above. If no signature area exists, omit it.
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


def _build_numbering_override_section(numbering_rules: Dict[str, Any]) -> str:
    """Build a prompt section that tells the LLM to use confirmed numbering patterns."""
    lines = [
        "### NUMBERING PATTERN OVERRIDE",
        "The user has confirmed specific numbering patterns for these document fields.",
        "For each field below, use the confirmed format pattern as the `default`",
        "value in the `props_schema` object — this REPLACES the original sample",
        "value from the Normalized Data for that field only:",
        "",
    ]
    for field_key, rule in numbering_rules.items():
        pattern = rule.get("format_pattern") if isinstance(rule, dict) else None
        if pattern:
            lines.append(f'- `{field_key}`: set `"default": "{pattern}"` in props_schema')
    lines.append("")
    lines.append("In the template JSX, still render these fields as `{props.field_name}` (no change).")
    lines.append("Other data fields NOT listed here use `{{field_name}}` placeholders as defaults.")
    return "\n".join(lines)


def build_claude_templatize_prompt(
    merged_jsx: str,
    normalized_data: Dict[str, Any],
    validation_report: Dict[str, Any],
    layout_metadata: Optional[Dict[str, Any]] = None,
    table_schema=None,
    numbering_rules: Optional[Dict[str, Any]] = None,
    document_type: Optional[str] = None,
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
    ])

    # Inject numbering pattern overrides after schema definition
    if numbering_rules:
        instruction_parts.append(_build_numbering_override_section(numbering_rules))

    instruction_parts.extend([
        PRESERVE_ORIGINAL_CONTENT_SECTION.strip(),
        WATERMARK_PRESERVATION_SECTION.strip(),
        SIGNATURE_LAYOUT_SECTION.strip(),
        SIGNATURE_PAD_SECTION.strip(),
        VALIDATION_WARNINGS_SECTION.strip(),
    ])

    # Inject document-type-specific hints
    if document_type == "receipt":
        instruction_parts.append(RECEIPT_HINTS_SECTION.strip())

    instructions = "\n".join(instruction_parts)

    # Build style guide from kimi layout metadata
    style_guide_ctx = ""
    if layout_metadata:
        style_guide = _build_style_guide(layout_metadata)
        if style_guide:
            style_guide_ctx = f"""
      **Style Guide (authoritative — from original document):**
      Apply these exact styles via inline `style={{{{}}}}` attributes on the matching elements.
      This includes color, font-weight, font-size, letter-spacing, and text-align.
      These override any Tailwind color/font/alignment classes from the source JSX.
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
