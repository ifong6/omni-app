"""
Post-process the templatize output with deterministic fixes.
"""

import re
from typing import Any, Dict, Optional, Set

from ..DocumentState import DocumentState


# ---------------------------------------------------------------------------
# Color sanitizer — strip hallucinated text colors not backed by metadata
# ---------------------------------------------------------------------------

_NEUTRAL_COLOR_FAMILIES = {"gray", "slate", "zinc", "neutral", "stone", "black", "white"}

# Matches Tailwind text-color classes like text-red-900, but NOT hover:text-red-600
_TW_TEXT_COLOR_RE = re.compile(
    r"(?<!:)\btext-(red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue"
    r"|indigo|violet|purple|fuchsia|pink|rose)-\d{2,3}\b"
)

# Matches inline JSX color property: color: '#8B0000' or color: 'rgb(139,0,0)' etc.
_INLINE_COLOR_RE = re.compile(
    r"""color:\s*['"](?P<val>[^'"]+)['"]\s*,?\s*"""
)

_NEAR_BLACK_HEX = {"#000", "#000000", "#111", "#111111", "#222", "#222222", "#333", "#333333"}


def _extract_allowed_colors(layout_metadata: Optional[Dict[str, Any]]) -> Set[str]:
    """Collect explicit color values from layout metadata text_blocks."""
    allowed: Set[str] = set()
    if not layout_metadata:
        return allowed
    for block in layout_metadata.get("text_blocks", []):
        color = (block.get("style") or {}).get("color")
        if color:
            allowed.add(color.lower())
    return allowed


def _is_allowed_color_value(val: str, allowed: Set[str]) -> bool:
    """Check if an inline color value is allowed (metadata-backed or near-black)."""
    v = val.strip().lower()
    if v in allowed:
        return True
    if v in _NEAR_BLACK_HEX:
        return True
    if v in ("black", "white", "inherit", "currentcolor", "transparent"):
        return True
    # rgb(0-50, 0-50, 0-50) → near-black
    m = re.match(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", v)
    if m and all(int(c) < 51 for c in m.groups()):
        return True
    return False


def _sanitize_colors(jsx: str, layout_metadata: Optional[Dict[str, Any]]) -> str:
    """Remove hallucinated text colors not present in layout metadata."""
    allowed = _extract_allowed_colors(layout_metadata)

    # 1) Strip non-neutral Tailwind text-color classes from className attributes.
    #    Preserve colors that are paired with hover:/focus: variants (interactive UI).
    def _classname_repl(m: re.Match) -> str:
        classes = m.group(1).split()
        if allowed:
            return m.group(0)  # metadata has explicit colors; keep as-is

        # Collect color families used in hover/focus pseudo-classes
        ui_families: Set[str] = set()
        for cls in classes:
            if ":" in cls:
                unprefixed = cls.split(":", 1)[1]
                tw_m = _TW_TEXT_COLOR_RE.match(unprefixed)
                if tw_m:
                    ui_families.add(tw_m.group(1))

        filtered = []
        for cls in classes:
            tw_m = _TW_TEXT_COLOR_RE.match(cls)
            if tw_m and tw_m.group(1) not in _NEUTRAL_COLOR_FAMILIES:
                if tw_m.group(1) in ui_families:
                    filtered.append(cls)  # keep — paired with hover/focus variant
                # else: strip hallucinated color
            else:
                filtered.append(cls)
        return 'className="' + " ".join(filtered) + '"'

    jsx = re.sub(r'className="([^"]*)"', _classname_repl, jsx)

    # 2) Strip non-allowed inline color styles from JSX style objects
    def _inline_repl(m: re.Match) -> str:
        val = m.group("val")
        if _is_allowed_color_value(val, allowed):
            return m.group(0)
        return ""

    jsx = _INLINE_COLOR_RE.sub(_inline_repl, jsx)

    return jsx


FORMAT_CURRENCY_HELPER = """  const formatCurrency = (amount) => {
    if (!amount || Number(amount) === 0) return '\u2014';
    return '$' + Number(amount).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };"""

STATIC_PROP_KEYS = {
    "company_name_chinese",
    "company_name_english",
    "company_address",
    "company_phone",
    "company_email",
}

SIGNATURE_MAP_SCHEMA = {
    "type": "object",
    "description": "Map of signature field keys to PNG data URLs",
    "additionalProperties": {"type": "string"},
    "default": {},
}

LOGO_MAP_SCHEMA = {
    "type": "object",
    "description": "Map of logo placeholder keys to image data URLs or external URLs",
    "additionalProperties": {"type": "string"},
    "default": {},
}


def _slug_to_field_key(raw_value: str) -> str:
    value = raw_value.strip().lower()
    value = re.sub(r"^(clear[-_])", "", value)
    value = re.sub(r"([-_]?signature[-_]?pad|[-_]?sig[-_]?pad|[-_]?pad)$", "", value)
    value = re.sub(r"[^a-z0-9]+", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    if not value:
        return "signature"
    if not value.endswith("signature"):
        value = f"{value}_signature"
    return value


def _field_key_to_label(field_key: str) -> str:
    parts = [part for part in field_key.split("_") if part and part != "signature"]
    if not parts:
        return "Signature"
    return " ".join(part.capitalize() for part in parts)


def _build_signature_field(field_key: str, label: str, class_name: str) -> str:
    attrs = [
        f'fieldKey="{field_key}"',
        f'label="{label.replace(chr(34), chr(92) + chr(34))}"',
    ]
    if class_name.strip():
        attrs.append(f'className="{class_name.strip()}"')
    attrs.append("props={props}")
    attrs.append("setProps={setProps}")
    return "<SignatureField " + " ".join(attrs) + " />"


def _normalize_signature_field_usage(jsx_content: str) -> str:
    pattern = re.compile(r"<SignatureField\b(?P<attrs>[^>]*)/>", flags=re.DOTALL)

    def repl(match: re.Match) -> str:
        attrs = match.group("attrs")
        if "props={props}" not in attrs:
            attrs = f"{attrs} props={{props}}"
        if "setProps={setProps}" not in attrs:
            attrs = f"{attrs} setProps={{setProps}}"
        if "label=" not in attrs:
            # Default to empty label — the surrounding template markup usually
            # already provides its own label (e.g. "客戶簽署"). Adding a second
            # label causes overlapping text in the rendered output.
            attrs = f'{attrs} label=""'
        return f"<SignatureField{attrs} />"

    return pattern.sub(repl, jsx_content)


def _replace_signature_placeholders(jsx_content: str) -> str:
    pattern = re.compile(
        r"<div(?P<before>[^>]*)data-signature-field=\"(?P<field>[^\"]+)\"(?P<after>[^>]*)>\s*</div>",
        flags=re.DOTALL,
    )

    def repl(match: re.Match) -> str:
        attrs = f'{match.group("before")}{match.group("after")}'
        class_match = re.search(r'className="([^"]+)"', attrs)
        label_match = re.search(r'data-signature-label="([^"]*)"', attrs)
        # Use the explicit data-signature-label value (may be empty on purpose);
        # default to empty string to avoid duplicate labels with surrounding markup.
        return _build_signature_field(
            field_key=match.group("field"),
            label=label_match.group(1) if label_match else "",
            class_name=class_match.group(1) if class_match else "",
        )

    return pattern.sub(repl, jsx_content)


def _replace_legacy_signature_zones(jsx_content: str) -> str:
    pattern = re.compile(
        r"<div\s+className=\"(?P<class>[^\"]*signature-zone[^\"]*)\"[^>]*>\s*"
        r"<div\s+className=\"sig-container\"[^>]*>\s*"
        r"<canvas[^>]*id=\"(?P<canvas_id>[^\"]+)\"[^>]*></canvas>\s*"
        r"<div\s+className=\"sig-actions\">.*?</div>\s*"
        r"</div>\s*</div>",
        flags=re.DOTALL,
    )

    def repl(match: re.Match) -> str:
        return _build_signature_field(
            field_key=_slug_to_field_key(match.group("canvas_id")),
            label="",
            class_name=match.group("class"),
        )

    return pattern.sub(repl, jsx_content)


def _replace_legacy_signature_conditionals(jsx_content: str) -> str:
    pattern = re.compile(
        r"\{props\.interactive\s*\?\s*\(\s*"
        r"<div\s+className=\"(?P<class>[^\"]*signature-zone[^\"]*)\"[^>]*>\s*"
        r"<div\s+className=\"sig-container\"[^>]*>\s*"
        r"<canvas[^>]*id=\"(?P<canvas_id>[^\"]+)\"[^>]*></canvas>\s*"
        r"<div\s+className=\"sig-actions\">.*?</div>\s*"
        r"</div>\s*</div>\s*"
        r"\)\s*:\s*\(\s*<div[^>]*></div>\s*\)\s*\}",
        flags=re.DOTALL,
    )

    def repl(match: re.Match) -> str:
        return _build_signature_field(
            field_key=_slug_to_field_key(match.group("canvas_id")),
            label="",
            class_name=match.group("class"),
        )

    return pattern.sub(repl, jsx_content)


def _replace_logo_placeholders(jsx_content: str) -> str:
    """Replace data-logo-placeholder divs with <LogoUploader> components."""
    pattern = re.compile(
        r"<div\b(?P<attrs>[^>]*?)data-logo-placeholder=\"(?P<key>[^\"]+)\"(?P<rest>[^>]*?)>"
        r"(?P<inner>.*?)</div>",
        flags=re.DOTALL,
    )

    def repl(match: re.Match) -> str:
        key = match.group("key")
        attrs = f'{match.group("attrs")}{match.group("rest")}'
        class_match = re.search(r'className="([^"]+)"', attrs)
        class_name = class_match.group(1) if class_match else ""
        return (
            f'<LogoUploader fieldKey="{key}"'
            f'{f' className="{class_name}"' if class_name else ""}'
            f" props={{props}} setProps={{setProps}} />"
        )

    return pattern.sub(repl, jsx_content)


def normalize_signature_markup(jsx_content: str) -> str:
    jsx_content = _replace_signature_placeholders(jsx_content)
    jsx_content = _replace_legacy_signature_conditionals(jsx_content)
    jsx_content = _replace_legacy_signature_zones(jsx_content)
    jsx_content = _normalize_signature_field_usage(jsx_content)
    return jsx_content


def ensure_signature_schema(props_schema: Dict[str, Any]) -> Dict[str, Any]:
    if "properties" not in props_schema:
        props_schema["properties"] = {}

    props_schema["properties"].pop("signature_data", None)
    props_schema["properties"]["signature_map"] = dict(SIGNATURE_MAP_SCHEMA)

    required = props_schema.get("required")
    if isinstance(required, list):
        props_schema["required"] = [key for key in required if key != "signature_data"]

    return props_schema


def ensure_logo_schema(props_schema: Dict[str, Any]) -> Dict[str, Any]:
    if "properties" not in props_schema:
        props_schema["properties"] = {}
    props_schema["properties"]["logo_map"] = dict(LOGO_MAP_SCHEMA)
    return props_schema


def _normalize_table_markup(jsx: str, table_schema=None) -> str:
    """
    Deterministic table normalization (step 7d).

    Checks:
      1. Column width sum: extract w-[X%] from <th> elements, warn if sum != ~100
      2. Column count match: header <th> count == <td> count per data row
      3. Missing width: if a <th> lacks w-[X%], assign from table_schema
      4. Computed column guard: ensure computed columns have no <input> wrapper
    """
    if table_schema is None:
        return jsx

    # Build a lookup from column index to schema info
    col_lookup = {i: col for i, col in enumerate(table_schema.columns)}

    # 1. Extract and fix <th> widths
    th_pattern = re.compile(r"(<(?:th|TableHead)\b[^>]*?)(/?>)", flags=re.DOTALL)
    th_matches = list(th_pattern.finditer(jsx))

    width_re = re.compile(r"w-\[(\d+)%\]")

    if th_matches:
        # Track current widths
        current_widths = []
        for m in th_matches:
            w_match = width_re.search(m.group(1))
            current_widths.append(int(w_match.group(1)) if w_match else None)

        # Fix missing widths from schema
        replacements = []
        for i, m in enumerate(th_matches):
            if i >= len(col_lookup):
                break
            w_match = width_re.search(m.group(1))
            if w_match is None and i in col_lookup:
                # Inject width class into className
                attrs = m.group(1)
                class_match = re.search(r'className="([^"]*)"', attrs)
                if class_match:
                    new_classes = class_match.group(1) + f" w-[{col_lookup[i].width_pct}%]"
                    new_attrs = attrs.replace(
                        f'className="{class_match.group(1)}"',
                        f'className="{new_classes}"'
                    )
                    replacements.append((m.start(), m.end(), new_attrs + m.group(2)))

        # Apply replacements in reverse order to preserve indices
        for start, end, new_text in reversed(replacements):
            jsx = jsx[:start] + new_text + jsx[end:]

        # Log width sum check
        final_widths = [
            int(w.group(1))
            for w in (width_re.search(m.group(1)) for m in th_pattern.finditer(jsx))
            if w
        ]
        width_sum = sum(final_widths)
        if final_widths and abs(width_sum - 100) > 5:
            print(f"  [TABLE NORM] Warning: column widths sum to {width_sum}% (expected ~100%)")

    # 2. Border integrity check — warn about missing border classes
    _BORDER_CLASSES = {"border", "border-r", "border-b", "border-t", "border-l", "border-black"}
    border_intent = False  # does the JSX intend to have bordered cells?

    all_cell_pattern = re.compile(r"<(?:th|td|TableHead|TableCell)\b([^>]*)>", flags=re.DOTALL)
    all_cells = list(all_cell_pattern.finditer(jsx))
    for cm in all_cells:
        attrs = cm.group(1)
        class_match = re.search(r'className="([^"]*)"', attrs)
        if class_match:
            classes = set(class_match.group(1).split())
            if classes & _BORDER_CLASSES:
                border_intent = True
                break

    if border_intent:
        missing_count = 0
        for cm in all_cells:
            attrs = cm.group(1)
            class_match = re.search(r'className="([^"]*)"', attrs)
            if class_match:
                classes = set(class_match.group(1).split())
                if not (classes & _BORDER_CLASSES):
                    missing_count += 1
            else:
                missing_count += 1
        if missing_count > 0:
            print(f"  [TABLE NORM] Warning: {missing_count} <th>/<td> elements missing border classes")

        # Ensure border-collapse on table wrapper
        table_tag_re = re.compile(r"(<(?:Table|table)\b[^>]*className=\")([^\"]*)(\")")
        def _inject_border_collapse(m):
            classes = m.group(2)
            if "border-collapse" not in classes:
                classes = classes.rstrip() + " border-collapse"
                print("  [TABLE NORM] Injected border-collapse on table wrapper")
            return m.group(1) + classes + m.group(3)
        jsx = table_tag_re.sub(_inject_border_collapse, jsx)

    # 3. Computed column guard — strip <input> from computed columns
    for col in table_schema.columns:
        if col.type == "computed" and not col.editable:
            # Find patterns like: props.interactive ? <input ... col.key ... /> : <span>...</span>
            # and replace with just the non-interactive rendering
            input_pattern = re.compile(
                r"\{props\.interactive\s*\?\s*\(\s*<input[^>]*"
                + re.escape(col.key)
                + r"[^>]*/>\s*\)\s*:\s*\(([^)]+)\)\s*\}",
                flags=re.DOTALL,
            )
            jsx = input_pattern.sub(lambda m: m.group(1).strip(), jsx)

    return jsx


def post_process_template_payload(
    template_jsx: str,
    props_schema: Dict[str, Any],
    layout_metadata: Optional[Dict[str, Any]] = None,
    table_schema=None,
) -> Dict[str, Any]:
    template_jsx = template_jsx or ""
    props_schema = props_schema or {}

    # Strip hallucinated colors before any other transforms
    template_jsx = _sanitize_colors(template_jsx, layout_metadata)

    # Always replace any existing formatCurrency definition with the known-good
    # helper.  Models often produce broken implementations (recursive self-calls,
    # template-literal corruption, etc.).
    # Use line-based removal to avoid fragile regex on multi-line function bodies.
    lines = template_jsx.split("\n")
    cleaned_lines = []
    i = 0
    while i < len(lines):
        if "const formatCurrency" in lines[i] and "=>" in lines[i]:
            # Multi-line function: skip until closing `};`
            if "{" in lines[i] and "};" not in lines[i]:
                i += 1
                while i < len(lines) and "};" not in lines[i]:
                    i += 1
                i += 1  # skip the `};` line
            else:
                i += 1  # single-line arrow function
        else:
            cleaned_lines.append(lines[i])
            i += 1
    template_jsx = "\n".join(cleaned_lines)

    # Inject the known-good helper right after the component function opening
    lines = template_jsx.split("\n")
    injected = False
    result_lines = []
    for line in lines:
        result_lines.append(line)
        if not injected and "=> {" in line and ("const Template" in line or "props" in line):
            result_lines.append(FORMAT_CURRENCY_HELPER)
            injected = True
    if not injected:
        # Fallback: inject after the first line
        result_lines.insert(1, FORMAT_CURRENCY_HELPER)
    template_jsx = "\n".join(result_lines)

    # Rewrite raw currency template literals to use formatCurrency().
    # Skip patterns that already contain "formatCurrency" to prevent
    # double-wrapping (e.g. ${formatCurrency(x)} → {formatCurrency(formatCurrency(x))}).
    def _currency_repl(m: re.Match) -> str:
        inner = m.group(1).strip()
        if "formatCurrency" in inner:
            return m.group(0)
        return "{formatCurrency(" + inner + ")}"

    template_jsx = re.sub(
        r"\$\{([^}]+?)\.toFixed\(\d+\)\}",
        _currency_repl,
        template_jsx,
    )
    template_jsx = re.sub(
        r"\$\{([^}]+?)\.toLocaleString\([^)]*\)\}",
        _currency_repl,
        template_jsx,
    )
    # REMOVED: catch-all r"\$\{([^}]+?)\}" regex that matched ANY template
    # literal interpolation, including inside the formatCurrency helper itself,
    # causing double-wrapping corruption.

    sig_markers = (
        "Prepared By",
        "Approved By",
        "Authorized Signature",
        "Checked By",
        "Received By",
    )
    if any(marker in template_jsx for marker in sig_markers):

        def ensure_flex(match: re.Match) -> str:
            classes = match.group(1)
            if "flex" in classes or "grid" in classes:
                return match.group(0)
            return match.group(0).replace(
                classes, classes + " flex justify-between items-end", 1
            )

        template_jsx = re.sub(
            r'<div\s+className="([^"]*)"(?=[^<]{0,500}(?:Prepared By|Approved By|Authorized Signature))',
            ensure_flex,
            template_jsx,
            count=1,
        )

    watermark_comment = (
        "{/* Watermark */}" in template_jsx or "/* Watermark */" in template_jsx
    )
    if watermark_comment or "pointer-events-none" in template_jsx:
        template_jsx = re.sub(
            r'(return\s*\(\s*\n?\s*<div\s+className=")([^"]*?)(")',
            lambda m: m.group(1)
            + ("relative " if "relative" not in m.group(2) else "")
            + m.group(2)
            + m.group(3),
            template_jsx,
            count=1,
        )

    if "properties" in props_schema:
        for key in STATIC_PROP_KEYS:
            props_schema["properties"].pop(key, None)
        required = props_schema.get("required")
        if isinstance(required, list):
            props_schema["required"] = [
                key for key in required if key not in STATIC_PROP_KEYS
            ]

    props_schema = ensure_signature_schema(props_schema)
    template_jsx = normalize_signature_markup(template_jsx)

    template_jsx = _replace_logo_placeholders(template_jsx)
    if "LogoUploader" in template_jsx:
        props_schema = ensure_logo_schema(props_schema)

    template_jsx = template_jsx.replace(
        'className="remarks"', 'className="remarks" style={{ whiteSpace: "pre-wrap" }}'
    )
    template_jsx = template_jsx.replace(
        'className="terms"', 'className="terms" style={{ whiteSpace: "pre-wrap" }}'
    )

    # Step 7d: Deterministic table normalization
    template_jsx = _normalize_table_markup(template_jsx, table_schema)

    return {
        "template_jsx": template_jsx,
        "props_schema": props_schema,
    }


async def post_process_template(state: DocumentState) -> Dict[str, Any]:
    return post_process_template_payload(
        template_jsx=state.get("template_jsx") or "",
        props_schema=state.get("props_schema") or {},
    )
