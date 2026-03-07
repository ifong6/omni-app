"""
Post-process the templatize output with deterministic fixes.
"""

import re
from typing import Any, Dict

from ..DocumentState import DocumentState


FORMAT_CURRENCY_HELPER = """  const formatCurrency = (amount) => {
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
    template_jsx: str, props_schema: Dict[str, Any]
) -> Dict[str, Any]:
    template_jsx = template_jsx or ""
    props_schema = props_schema or {}

    # Always replace any existing formatCurrency definition with the known-good
    # helper.  Models often produce broken implementations (recursive self-calls,
    # template-literal corruption, etc.).
    template_jsx = re.sub(
        r"  const formatCurrency\s*=\s*\([^)]*\)\s*=>[\s\S]*?;\n",
        FORMAT_CURRENCY_HELPER + "\n",
        template_jsx,
        count=1,
    )
    # If no definition existed, inject it after the first const ... .reduce(...) line
    if "formatCurrency" not in template_jsx:
        lines = template_jsx.split("\n")
        insert_idx = None
        for i, line in enumerate(lines):
            if ".reduce(" in line and "const " in line:
                insert_idx = i + 1
                break
        if insert_idx:
            lines.insert(insert_idx, "")
            lines.insert(insert_idx + 1, FORMAT_CURRENCY_HELPER)
            template_jsx = "\n".join(lines)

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
