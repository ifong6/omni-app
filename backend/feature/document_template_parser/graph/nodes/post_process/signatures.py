"""Signature field handling — normalization, placeholder replacement, schema."""

import re
from typing import Any, Dict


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


def _detect_missing_signature_fields(jsx_content: str) -> list[tuple[str, str]]:
    """
    Scan for signature-related text labels that lack a corresponding <SignatureField>.
    Returns list of (label_text, suggested_field_key) tuples for missing fields.
    """
    # Common signature label patterns across languages
    sig_labels = [
        (r'審核[：:]', 'reviewed_by_signature'),
        (r'審批[：:]', 'approved_by_signature'),
        (r'制單人[：:]', 'prepared_by_signature'),
        (r'廠商核實[：:]', 'vendor_verified_signature'),
        (r'Prepared By[：:]?', 'prepared_by_signature'),
        (r'Checked By[：:]?', 'checked_by_signature'),
        (r'Approved By[：:]?', 'approved_by_signature'),
        (r'Authorized Signature[：:]?', 'authorized_signature'),
        (r'Customer Signature[：:]?', 'customer_signature'),
        (r'Received By[：:]?', 'received_by_signature'),
    ]

    missing = []
    for pattern, field_key in sig_labels:
        matches = list(re.finditer(pattern, jsx_content, re.IGNORECASE))
        for m in matches:
            # Check if there's a SignatureField within ~500 chars before OR after
            # this label.  The SignatureField may live in a sibling div above the
            # label div, so we must look in both directions.
            region_start = max(0, m.start() - 500)
            region_end = min(len(jsx_content), m.end() + 500)
            search_region = jsx_content[region_start:region_end]
            if f'fieldKey="{field_key}"' not in search_region and \
               '<SignatureField' not in search_region and \
               'data-signature-field' not in search_region:
                missing.append((m.group(0), field_key))

    return missing


def _repair_asymmetric_signatures(jsx_content: str) -> str:
    """
    Detect dual-signature footers where one side has a <SignatureField> but the
    other side only has a decorative border-b line (signature underline) without
    a pad.  Inject a <SignatureField> before the orphan line.
    """
    footer_pattern = re.compile(
        r"(<footer\b[^>]*>)(.*?)(</footer>)", flags=re.DOTALL
    )
    footer_match = footer_pattern.search(jsx_content)
    if not footer_match:
        return jsx_content

    footer_inner = footer_match.group(2)

    # Only repair when exactly 1 SignatureField exists (asymmetric)
    if footer_inner.count("<SignatureField") != 1:
        return jsx_content

    # Look for empty divs with border-b + border-black — signature lines
    sig_line_re = re.compile(
        r"<div\s[^>]*?className=\"[^\"]*\bborder-b\b[^\"]*\bborder-black\b[^\"]*\"[^>]*>\s*</div>",
        flags=re.DOTALL,
    )
    sig_lines = list(sig_line_re.finditer(footer_inner))
    if not sig_lines:
        return jsx_content

    # Find the position of the existing SignatureField
    sf_pos = footer_inner.index("<SignatureField")

    for sig_line in sig_lines:
        # Check if this sig line is in the same container as the existing
        # SignatureField.  Look for a </div>...<div boundary between them.
        between_start = min(sf_pos, sig_line.start())
        between_end = max(sf_pos, sig_line.start())
        between = footer_inner[between_start:between_end]

        # Count container boundaries: if there's a </div> followed by a <div
        # between them, they're in separate sibling containers.
        if "</div>" in between and re.search(r"</div>\s*<div", between, re.DOTALL):
            pass  # different containers — this sig line needs a pad
        else:
            continue  # same container — skip

        # Infer field key from surrounding context
        before = footer_inner[max(0, sig_line.start() - 300) : sig_line.start()]
        after = footer_inner[sig_line.end() : min(len(footer_inner), sig_line.end() + 300)]
        context = (before + after).lower()
        if "prepared_by" in context or "制單人" in context or "制单人" in context:
            field_key = "prepared_by_signature"
        elif "approved" in context or "審批" in context or "审批" in context:
            field_key = "approved_by_signature"
        elif "reviewed" in context or "審核" in context or "审核" in context:
            field_key = "reviewed_by_signature"
        elif "customer" in context or "客戶" in context or "客户" in context:
            field_key = "customer_signature"
        else:
            field_key = "authorized_signature"

        # Check if the existing SignatureField's side has a label with
        # vertical spacing (mb-X).  Add a matching spacer so both sides
        # align at the same height — prevents 錯位 (misalignment).
        sf_context = footer_inner[max(0, sf_pos - 300) : sf_pos]
        label_mb = re.search(r'<p\b[^>]*\bmb-(\d+)\b[^>]*>', sf_context)
        spacer = ""
        if label_mb:
            spacer = f'<div className="mb-{label_mb.group(1)}"></div>\n          '

        sig_field = (
            spacer
            + '<SignatureField fieldKey="' + field_key + '" label="" '
            + "props={props} setProps={setProps} />\n          "
        )
        footer_inner = (
            footer_inner[: sig_line.start()]
            + sig_field
            + footer_inner[sig_line.end() :]
        )
        print(f"  [SIG_NORMALIZE] Injected missing <SignatureField> (fieldKey={field_key})")
        break  # one repair per pass to keep indices valid

    return (
        jsx_content[: footer_match.start(2)]
        + footer_inner
        + jsx_content[footer_match.end(2) :]
    )


def _clean_signature_container_styles(jsx_content: str) -> str:
    """Strip conflicting inline styles from divs that wrap a <SignatureField>.

    The LLM often generates signature containers with borderBottom + height
    constraints (e.g. ``height: '30px', borderBottom: '1px solid #333'``).
    Since SignatureField renders its own styled box, these cause overflow
    and misalignment.  Remove height/borderBottom from the wrapping div
    and ensure the SignatureField container has adequate padding.
    """
    # Match: <div ... style={{ ... }}> followed (possibly with whitespace) by <SignatureField
    pattern = re.compile(
        r"(<div\b[^>]*?style=\{\{)([^}]*?)(\}\}[^>]*>)"
        r"(\s*<SignatureField\b)",
        flags=re.DOTALL,
    )

    def _clean(m: re.Match) -> str:
        prefix = m.group(1)
        styles = m.group(2)
        suffix = m.group(3)
        sig_tag = m.group(4)

        original_styles = styles

        # Strip borderBottom, height, border from the container style
        styles = re.sub(r",?\s*borderBottom:\s*['\"][^'\"]*['\"]", "", styles)
        styles = re.sub(r",?\s*height:\s*['\"][^'\"]*['\"]", "", styles)
        styles = re.sub(r",?\s*border:\s*['\"][^'\"]*['\"]", "", styles)
        # Clean up leading/trailing commas and whitespace
        styles = re.sub(r"^\s*,\s*", "", styles)
        styles = re.sub(r",\s*$", "", styles)

        # Add marginBottom for spacing below the signature box
        if "marginBottom" not in styles:
            styles = styles.rstrip()
            if styles and not styles.endswith(","):
                styles += ","
            styles += " marginBottom: '12px'"

        if styles != original_styles:
            print(f"  [SIG_NORMALIZE] Cleaned container styles for SignatureField")

        return prefix + styles + suffix + sig_tag

    return pattern.sub(_clean, jsx_content)


def normalize_signature_markup(jsx_content: str) -> str:
    jsx_content = _replace_signature_placeholders(jsx_content)
    jsx_content = _replace_legacy_signature_conditionals(jsx_content)
    jsx_content = _replace_legacy_signature_zones(jsx_content)
    jsx_content = _normalize_signature_field_usage(jsx_content)

    # Clean container styles that conflict with SignatureField's own box
    jsx_content = _clean_signature_container_styles(jsx_content)

    # Auto-repair missing signature fields
    missing = _detect_missing_signature_fields(jsx_content)
    if missing:
        print(f"  [SIG_NORMALIZE] Auto-repairing {len(missing)} missing signature fields")
        for label, field_key in missing:
            # Find the label and inject a SignatureField right after it
            pattern = re.escape(label) + r'(\s*)'
            replacement = label + r'\1\n          <SignatureField fieldKey="' + field_key + \
                         r'" label="" props={props} setProps={setProps} />'
            jsx_content = re.sub(pattern, replacement, jsx_content, count=1)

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
