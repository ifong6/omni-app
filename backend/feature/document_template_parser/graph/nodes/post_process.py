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


def post_process_template_payload(
    template_jsx: str,
    props_schema: Dict[str, Any],
    layout_metadata: Optional[Dict[str, Any]] = None,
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
    # Skip flex enforcement if CSS Grid is already used for signature layout
    # (e.g. from the step 7.5 signature normalizer)
    has_grid_footer = "gridTemplateColumns" in template_jsx
    if any(marker in template_jsx for marker in sig_markers) and not has_grid_footer:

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

    template_jsx = template_jsx.replace(
        'className="remarks"', 'className="remarks" style={{ whiteSpace: "pre-wrap" }}'
    )
    template_jsx = template_jsx.replace(
        'className="terms"', 'className="terms" style={{ whiteSpace: "pre-wrap" }}'
    )

    return {
        "template_jsx": template_jsx,
        "props_schema": props_schema,
    }


async def post_process_template(state: DocumentState) -> Dict[str, Any]:
    return post_process_template_payload(
        template_jsx=state.get("template_jsx") or "",
        props_schema=state.get("props_schema") or {},
    )
