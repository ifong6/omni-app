"""
Post-process the templatize output with deterministic fixes.
"""

import re
from typing import Any, Dict, Optional, Set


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


# ---------------------------------------------------------------------------
# Dual-styling stripper — remove Tailwind classes that duplicate inline styles
# ---------------------------------------------------------------------------

_TW_TO_CSS = {
    "text-[":       "fontSize",
    "font-bold":    "fontWeight",
    "font-semibold":"fontWeight",
    "font-normal":  "fontWeight",
    "tracking-[":   "letterSpacing",
    "leading-[":    "lineHeight",
}

_TW_CLASS_RE = re.compile(
    r"(text-\[\d+px\]|font-bold|font-semibold|font-normal|tracking-\[[^\]]+\]|leading-\[[^\]]+\])"
)


def _strip_redundant_tailwind(jsx: str) -> str:
    """When an element has both a Tailwind class and an inline style for the
    same property, strip the Tailwind class. Inline style wins."""

    def _process_element(m: re.Match) -> str:
        full = m.group(0)
        class_m = re.search(r'className="([^"]*)"', full)
        style_m = re.search(r'style=\{\{([^}]*)\}\}', full)
        if not class_m or not style_m:
            return full

        style_text = style_m.group(1)
        classes = class_m.group(1).split()
        filtered = []
        for cls in classes:
            # Check if any TW prefix matches and the CSS equivalent exists in style
            redundant = False
            for tw_prefix, css_prop in _TW_TO_CSS.items():
                if cls.startswith(tw_prefix) or cls == tw_prefix:
                    if css_prop in style_text:
                        redundant = True
                        break
            if not redundant:
                filtered.append(cls)

        if len(filtered) == len(classes):
            return full
        new_classname = 'className="' + " ".join(filtered) + '"'
        return full[:class_m.start()] + new_classname + full[class_m.end():]

    # Match opening JSX tags that have both className and style
    return re.sub(r'<\w+\b[^>]*className="[^"]*"[^>]*style=\{\{[^}]*\}\}[^>]*/?>',
                  _process_element, jsx)


# ---------------------------------------------------------------------------
# Root font-weight stripper — remove font-bold/font-semibold from root div
# ---------------------------------------------------------------------------

def _strip_root_font_weight(jsx: str) -> str:
    """Remove font-bold/font-semibold from the root div's className."""
    return_idx = jsx.find('return (')
    if return_idx == -1:
        return_idx = jsx.find('return(')
    if return_idx == -1:
        return jsx

    marker = 'className="'
    start = jsx.find(marker, return_idx)
    if start == -1:
        return jsx
    start += len(marker)
    end = jsx.find('"', start)
    if end == -1:
        return jsx

    classes = jsx[start:end].split()
    filtered = [c for c in classes if c not in ("font-bold", "font-semibold")]
    if len(filtered) == len(classes):
        return jsx
    print("  [POST] Stripped root font-weight class")
    return jsx[:start] + " ".join(filtered) + jsx[end:]


def _ensure_root_bottom_padding(jsx: str) -> str:
    """Ensure the root container has pb-20 bottom padding for footer visibility."""
    return_idx = jsx.find('return (')
    if return_idx == -1:
        return_idx = jsx.find('return(')
    if return_idx == -1:
        return jsx

    marker = 'className="'
    start = jsx.find(marker, return_idx)
    if start == -1:
        return jsx
    start += len(marker)
    end = jsx.find('"', start)
    if end == -1:
        return jsx

    classes = jsx[start:end]
    # Check if any pb- class already exists
    if re.search(r'\bpb-\d+\b', classes):
        return jsx
    
    new_classes = classes.rstrip() + " pb-20"
    print("  [POST] Injected pb-20 on root container for footer visibility")
    return jsx[:start] + new_classes + jsx[end:]


def _ensure_footer_spacing(jsx: str) -> str:
    """Ensure footer has proper top margin (mt-8) instead of mt-auto."""
    # Replace mt-auto on footer with mt-8 pt-4
    jsx = re.sub(
        r'(<footer\s+className="[^"]*)\bmt-auto\b([^"]*")',
        lambda m: m.group(1) + 'mt-8 pt-4' + m.group(2),
        jsx,
    )
    
    # If footer has no margin class at all, add mt-8
    footer_re = re.compile(r'<footer\s+className="([^"]*)"')
    match = footer_re.search(jsx)
    if match:
        classes = match.group(1)
        if not re.search(r'\bmt-\d+\b', classes) and 'mt-auto' not in classes:
            new_classes = classes.rstrip() + " mt-8"
            jsx = jsx[:match.start(1)] + new_classes + jsx[match.end(1):]
            print("  [POST] Injected mt-8 on footer for spacing")
    
    return jsx


def _auto_size_textareas(jsx: str, props_schema: Optional[Dict[str, Any]] = None) -> str:
    """Auto-size textarea min-height based on the number of lines in default content.

    LLM often generates ``min-h-[60px]`` (~3 lines) which clips longer content
    like remarks or terms.  Compute a better height from the schema default
    value's line count: ``line_count * 20px + 16px`` (padding).
    """
    properties = (props_schema or {}).get("properties", {})
    if not properties:
        return jsx

    # Match <textarea ... value={props.FIELD} ... min-h-[NNpx] ...>
    textarea_re = re.compile(
        r"(<textarea\b[^>]*?)"                     # group 1: everything before closing >
        r"(>|/>)",                                  # group 2: closing
        flags=re.DOTALL,
    )

    def _resize(m: re.Match) -> str:
        tag = m.group(1)

        # Extract the prop key from value={props.X || ''} or value={props.X}
        prop_match = re.search(r"value=\{props\.(\w+)", tag)
        if not prop_match:
            print(f"    [AUTOSIZE] textarea found but no value={{props.X}} match")
            return m.group(0)

        prop_key = prop_match.group(1)
        prop = properties.get(prop_key)
        if not isinstance(prop, dict):
            print(f"    [AUTOSIZE] {prop_key}: not in schema, skipping")
            return m.group(0)

        default_val = prop.get("default", "")
        if not isinstance(default_val, str) or not default_val.strip():
            print(f"    [AUTOSIZE] {prop_key}: empty/non-string default, skipping")
            return m.group(0)

        line_count = default_val.count("\n") + 1
        if line_count <= 3:
            print(f"    [AUTOSIZE] {prop_key}: {line_count} lines (<=3), keeping default")
            return m.group(0)  # 60px is fine for ≤3 lines

        target_h = line_count * 24 + 16  # 24px per line + 16px padding

        # Replace existing min-h-[NNpx] or inject one
        minh_re = re.compile(r"min-h-\[\d+px\]")
        if minh_re.search(tag):
            new_tag = minh_re.sub(f"min-h-[{target_h}px]", tag)
        else:
            # Inject into className if present
            cn_match = re.search(r'className="([^"]*)"', tag)
            if cn_match:
                new_classes = cn_match.group(1).rstrip() + f" min-h-[{target_h}px]"
                new_tag = tag[:cn_match.start(1)] + new_classes + tag[cn_match.end(1):]
            else:
                return m.group(0)

        print(f"  [POST] Auto-sized textarea for {prop_key}: {line_count} lines -> min-h-[{target_h}px]")
        return new_tag + m.group(2)

    textarea_count = len(textarea_re.findall(jsx))
    print(f"    [AUTOSIZE] Found {textarea_count} <textarea> tags in JSX")
    return textarea_re.sub(_resize, jsx)


def _fix_footer_contact_position(jsx: str) -> str:
    """Convert viewport-fixed footer contact bars to normal document flow.

    Kimi sometimes generates ``fixed bottom-0 left-0 right-0`` for footer
    contact bars, which pins them to the browser viewport instead of
    sitting at the bottom of the document content.  Convert to normal flow
    and replace ``justify-between`` with ``justify-center gap-8`` so items
    cluster with moderate gaps rather than stretching edge-to-edge.
    """
    fixed_pattern = r'\bfixed\s+bottom-0\s+left-0\s+right-0\b'
    if not re.search(fixed_pattern, jsx):
        return jsx

    jsx = re.sub(fixed_pattern, 'mt-8', jsx)

    # Replace justify-between → justify-center gap-8 and drop narrow px-*
    # padding on the same footer bar so body padding is inherited instead.
    jsx = re.sub(
        r'(mt-8\s+flex\s+)justify-between(\s+text-xs\s+)px-\d+',
        r'\1justify-center gap-8\2',
        jsx,
    )
    print("  [POST] Fixed footer contact bar: removed fixed positioning, adjusted spacing")
    return jsx


# ---------------------------------------------------------------------------
# Item mutation fixer — rewrite direct property assignment to spread syntax
# ---------------------------------------------------------------------------

_MUTATION_BUG_RE = re.compile(
    r"(new\w*Items)\[(\w+)\]\.(\w+)\s*=\s*([^;]+);",
)


def _fix_item_mutation_pattern(jsx: str) -> str:
    """Fix direct mutation: newItems[i].field = val → newItems[i] = {...newItems[i], field: val}"""
    def _repl(m: re.Match) -> str:
        arr, idx, field, val = m.group(1), m.group(2), m.group(3), m.group(4).strip()
        return f"{arr}[{idx}] = {{ ...{arr}[{idx}], {field}: {val} }};"

    result = _MUTATION_BUG_RE.sub(_repl, jsx)
    if result != jsx:
        count = len(_MUTATION_BUG_RE.findall(jsx))
        print(f"  [POST] Fixed {count} direct mutation pattern(s)")
    return result


# ---------------------------------------------------------------------------
# setProps functional updater fixer — convert object form to functional form
# ---------------------------------------------------------------------------

def _fix_setprops_object_form(jsx: str) -> str:
    """Convert setProps({ ...props, X }) → setProps(prev => ({ ...prev, X }))

    Uses brace-depth tracking to find the matching closing `})` and rewrite
    with correct parenthesisation: `setProps(prev => ({ ...prev, X }))`.
    """
    result = jsx
    search_start = 0
    count = 0

    while True:
        # Find next occurrence of the pattern
        idx = result.find("setProps({ ...props,", search_start)
        if idx == -1:
            idx = result.find("setProps({...props,", search_start)
        if idx == -1:
            break

        # Find the opening brace of the object literal
        brace_start = result.index("{", idx + len("setProps("))
        depth = 0
        i = brace_start
        while i < len(result):
            if result[i] == "{":
                depth += 1
            elif result[i] == "}":
                depth -= 1
                if depth == 0:
                    # i points to the closing }, result[i+1] should be ")"
                    inner = result[brace_start + 1 : i]  # object contents
                    inner = inner.replace("...props,", "...prev,", 1)
                    inner = inner.replace("...props ", "...prev ", 1)
                    replacement = f"setProps(prev => ({{{inner}}}))"
                    # +2 to skip the original `})`
                    result = result[:idx] + replacement + result[i + 2 :]
                    count += 1
                    search_start = idx + len(replacement)
                    break
            i += 1
        else:
            break  # unterminated — stop to avoid infinite loop

    if count:
        print(f"  [POST] Converted {count} setProps({{...props}}) to functional form")
    return result


# ---------------------------------------------------------------------------
# Ghost input ternary stripper — replace interactive ternaries with always-on
# ---------------------------------------------------------------------------

_DATA_FIELD_TERNARY_RE = re.compile(
    r"\{props\.interactive\s*\?\s*\(\s*<input\b[^>]*"
    r"value=\{props\.(\w+)\}"
    r"[^>]*/>\s*\)\s*:\s*\(\s*<span[^>]*>\{props\.\1\}</span>\s*\)\s*\}",
    flags=re.DOTALL,
)

# Data field keys that should NOT be converted (they need interactive gating)
_EXEMPT_FIELDS = {"items", "signature_map", "logo_map", "interactive"}


def _strip_data_field_ternaries(jsx: str) -> str:
    """Replace props.interactive ternary for data fields with always-on ghost inputs."""
    def _repl(m: re.Match) -> str:
        field = m.group(1)
        if field in _EXEMPT_FIELDS:
            return m.group(0)
        return (
            f'<input value={{props.{field}}} '
            f'onChange={{(e) => setProps(prev => ({{ ...prev, {field}: e.target.value }}))}} '
            f'className="bg-transparent border-none outline-none w-full '
            f'focus:border-b focus:border-blue-300 focus:bg-blue-50/30" '
            f'style={{{{ font: "inherit", color: "inherit", padding: 0 }}}} />'
        )

    result = _DATA_FIELD_TERNARY_RE.sub(_repl, jsx)
    if result != jsx:
        print("  [POST] Converted data-field ternaries to ghost inputs")
    return result


FORMAT_CURRENCY_HELPER = """  const formatCurrency = (amount) => {
    const num = Number(amount);
    if (isNaN(num)) return '\u2014';
    return '$' + num.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };"""

STATIC_PROP_KEYS = {
    "company_name",
    "company_name_en",
    "company_name_chinese",
    "company_name_english",
    "company_address",
    "company_phone",
    "company_fax",
    "company_email",
}

# Prefix-based static detection: any prop key starting with "company_" is a
# static company identity field that should keep its original value.
# Excludes date/signature fields which happen to start with "company_".
_STATIC_PREFIX = "company_"
_STATIC_PREFIX_EXCLUDES = ("_date", "_signature")


def _is_static_company_field(key: str) -> bool:
    """Check if a key is a static company identity field (name, address, phone, etc.).

    Excludes fields like company_signature, company_signature_date which
    are not company identity but happen to start with company_.
    """
    if key in STATIC_PROP_KEYS:
        return True
    if key.startswith(_STATIC_PREFIX):
        # Check the part after "company_" for excluded terms
        remainder = key[len(_STATIC_PREFIX):]
        for excl in _STATIC_PREFIX_EXCLUDES:
            # Match both "signature" and "_signature_date" patterns
            excl_bare = excl.lstrip("_")
            if remainder == excl_bare or remainder.startswith(excl_bare + "_") or remainder.endswith(excl):
                return False
        return True
    return False

# Fields whose schema defaults should keep original values (not be replaced
# with {{placeholder}} markers).
_SCHEMA_KEEP_ORIGINAL = {
    "remarks", "terms_and_conditions",
    "interactive", "signature_map", "logo_map",
}
_SCHEMA_NUMBER_SUFFIXES = ("_number", "_no")

# Signer-name field patterns — company signer names keep original values.
_SIGNER_NAME_RE = re.compile(
    r"_signature_name$|_by$|_by_name$|_signer_name$|_signer$"
)


def _is_signer_name_field(key: str) -> bool:
    """Check if a field key matches the signer-name pattern."""
    return bool(_SIGNER_NAME_RE.search(key))


def _replace_detected_literals_in_jsx(
    template_jsx: str,
    numbering_rules: Optional[Dict[str, Any]],
    props_schema: Optional[Dict[str, Any]] = None,
) -> str:
    """Replace literal document-number values in JSX with {props.field_key}.

    After Claude templatizes, document-number fields sometimes retain their
    original sample value in the JSX markup (e.g. value="Q-JCP- 24-03-2")
    instead of being replaced with a prop reference.  This deterministic pass
    catches any remaining literals and substitutes the correct prop expression.
    """
    if not numbering_rules:
        print("  [POST] _replace_detected_literals_in_jsx: no numbering_rules, skipping")
        return template_jsx

    print(f"  [POST] _replace_detected_literals_in_jsx: keys={list(numbering_rules.keys())}")
    properties = (props_schema or {}).get("properties", {})

    for field_key, rule in numbering_rules.items():
        if not isinstance(rule, dict):
            continue
        example = rule.get("example_value", "")
        if not example or len(example) < 3:
            continue

        # Resolve the actual prop key in the schema (handle _number/_no mismatch)
        prop_key = field_key
        if field_key not in properties:
            if field_key.endswith("_number"):
                alt = field_key[: -len("_number")] + "_no"
            elif field_key.endswith("_no"):
                alt = field_key[: -len("_no")] + "_number"
            else:
                alt = None
            if alt and alt in properties:
                prop_key = alt

        prop_ref = "{props." + prop_key + "}"

        # Skip if already replaced
        if prop_ref in template_jsx:
            continue

        # Replace exact literal, then whitespace-normalized, then fully collapsed
        replaced = False
        if example in template_jsx:
            template_jsx = template_jsx.replace(example, prop_ref)
            replaced = True

        if not replaced:
            normalized = re.sub(r"\s+", " ", example).strip()
            if normalized != example and normalized in template_jsx:
                template_jsx = template_jsx.replace(normalized, prop_ref)
                replaced = True

        if not replaced:
            collapsed = re.sub(r"\s+", "", example)
            if collapsed != example and collapsed in template_jsx:
                template_jsx = template_jsx.replace(collapsed, prop_ref)
                replaced = True

        if replaced:
            print(f"  [POST] Replaced literal in JSX: {example!r} -> {prop_ref}")

    return template_jsx


def _apply_numbering_patterns(
    props_schema: dict,
    numbering_rules: Optional[Dict[str, Any]],
) -> dict:
    """Deterministically set document-number schema defaults to their detected
    numbering format pattern.

    Document-number fields (``*_number`` / ``*_no``) are intentionally exempt
    from placeholder sanitization, so without this step their default falls back
    to whatever raw value the LLM transcribed from the source document (often
    noisy, e.g. ``"INV-JCP- 24-03-2-2"``).  When a numbering pattern was detected
    or user-confirmed upstream, write the inferred ``format_pattern`` into the
    field default so the template carries a reusable pattern (e.g.
    ``"INV-{job_ref}-{year}-{sequence:2d}-{sequence:1d}"``) rather than a stale
    literal.  This makes pattern application reliable instead of prompt-dependent.
    """
    if not numbering_rules:
        print("  [POST] _apply_numbering_patterns: no numbering_rules, skipping")
        return props_schema

    print(f"  [POST] _apply_numbering_patterns: keys={list(numbering_rules.keys())}")
    properties = props_schema.get("properties", {})
    for field_key, rule in numbering_rules.items():
        if not field_key.endswith(_SCHEMA_NUMBER_SUFFIXES):
            continue
        prop = properties.get(field_key)
        # If exact key not found, try alternate suffix (_number <-> _no)
        if not isinstance(prop, dict):
            if field_key.endswith("_number"):
                alt_key = field_key[:-len("_number")] + "_no"
            elif field_key.endswith("_no"):
                alt_key = field_key[:-len("_no")] + "_number"
            else:
                alt_key = None
            if alt_key:
                prop = properties.get(alt_key)
                if isinstance(prop, dict):
                    print(f"  [POST] Numbering key fallback: {field_key} -> {alt_key}")
        if not isinstance(prop, dict):
            continue
        pattern = ""
        if isinstance(rule, dict):
            pattern = rule.get("format_pattern") or ""
        if pattern:
            prop["default"] = pattern
            prop["source"] = "pattern"
            print(f"  [POST] Numbering pattern applied: {field_key} = {pattern!r}")
    return props_schema


def _sanitize_schema_defaults(props_schema: dict) -> dict:
    """Replace original document values with {{placeholder}} markers.

    Exempt: remarks, terms_and_conditions, document number fields (*_number,
    *_no), boolean/object fields, and fields already using {{...}} placeholders.
    """
    properties = props_schema.get("properties", {})
    for key, prop in properties.items():
        if key in _SCHEMA_KEEP_ORIGINAL:
            # Boilerplate: company standard text (remarks, T&C), pre-filled but editable
            if prop.get("type") == "string" and "default" in prop:
                val = prop["default"]
                if isinstance(val, str) and val.strip() and not val.startswith("{{"):
                    prop["source"] = "boilerplate"
            continue
        if key.endswith(_SCHEMA_NUMBER_SUFFIXES):
            # Number fields: kept as-is here; _apply_numbering_patterns may
            # overwrite to source="pattern" if a format pattern is detected.
            if prop.get("type") == "string" and "default" in prop:
                val = prop["default"]
                if isinstance(val, str) and val.strip() and not val.startswith("{{"):
                    prop["source"] = "boilerplate"
            continue
        if prop.get("x-ui-state"):
            continue
        if _is_static_company_field(key):
            # Company identity fields are static labels — keep original values
            if prop.get("type") == "string" and "default" in prop:
                prop["source"] = "constant"
                prop["x-static"] = True
                print(f"  [POST] Schema default kept (static): {key}")
            continue
        prop_type = prop.get("type")
        if prop_type == "string" and "default" in prop:
            val = prop["default"]
            if isinstance(val, str) and not val.startswith("{{"):
                # Trust Claude's non-placeholder default for signer name fields.
                # Company-side signer names are fixed (same person signs all docs)
                # and should keep the original value as a pre-filled default.
                # Empty/blank values still get placeholdered (customer side).
                if _is_signer_name_field(key) and val.strip():
                    prop["source"] = "constant"
                    print(f"  [POST] Schema default kept (company signer): {key} = {val!r}")
                    continue
                prop["default"] = "{{" + key + "}}"
                prop["source"] = "extract"
                print(f"  [POST] Schema default → placeholder: {key}")
        elif prop_type == "array" and key == "items" and "default" in prop:
            new_default = []
            for item in prop["default"]:
                sanitized = {}
                for item_key, item_val in item.items():
                    if item_key == "id":
                        sanitized[item_key] = item_val
                    elif isinstance(item_val, str) and not item_val.startswith("{{"):
                        sanitized[item_key] = "{{" + item_key + "}}"
                    elif isinstance(item_val, (int, float)) and item_key != "id":
                        sanitized[item_key] = 0
                    else:
                        sanitized[item_key] = item_val
                new_default.append(sanitized)
            if new_default != prop["default"]:
                print("  [POST] Schema default → placeholder: items array")
            prop["default"] = new_default
    return props_schema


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


# ---------------------------------------------------------------------------
# Shadcn table component replacement — native HTML equivalents
# ---------------------------------------------------------------------------

_SHADCN_REPLACEMENTS = [
    ("<Table ", "<table "),  ("<Table>", "<table>"),
    ("</Table>", "</table>"),
    ("<TableHeader ", "<thead "), ("<TableHeader>", "<thead>"),
    ("</TableHeader>", "</thead>"),
    ("<TableBody ", "<tbody "),  ("<TableBody>", "<tbody>"),
    ("</TableBody>", "</tbody>"),
    ("<TableFooter ", "<tfoot "), ("<TableFooter>", "<tfoot>"),
    ("</TableFooter>", "</tfoot>"),
    ("<TableRow ", "<tr "),      ("<TableRow>", "<tr>"),
    ("</TableRow>", "</tr>"),
    ("<TableHead ", "<th "),     ("<TableHead>", "<th>"),
    ("</TableHead>", "</th>"),
    ("<TableCell ", "<td "),     ("<TableCell>", "<td>"),
    ("</TableCell>", "</td>"),
    ("<TableCaption ", "<caption "), ("<TableCaption>", "<caption>"),
    ("</TableCaption>", "</caption>"),
]


def _replace_shadcn_table_components(jsx: str) -> str:
    """Replace shadcn/ui Table components with native HTML table elements."""
    for old, new in _SHADCN_REPLACEMENTS:
        jsx = jsx.replace(old, new)
    return jsx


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

        # Inject table-layout: fixed when percentage widths are present
        if any(w is not None for w in current_widths):
            table_style_re = re.compile(r'(<(?:Table|table)\b[^>]*?)(/?>)')
            def _inject_fixed_layout(m):
                attrs = m.group(1)
                if 'tableLayout' in attrs or 'table-layout' in attrs:
                    return m.group(0)
                if 'style={{' in attrs:
                    return attrs.replace('style={{', 'style={{ tableLayout: "fixed", ') + m.group(2)
                return attrs + ' style={{ tableLayout: "fixed" }}' + m.group(2)
            jsx = table_style_re.sub(_inject_fixed_layout, jsx, count=1)
            print("  [TABLE NORM] Injected table-layout: fixed")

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


# Components provided by the rendering environment — strip if LLM generates them.
_EXTERNAL_COMPONENT_PREFIXES = ("const SignatureField", "const LogoUploader")


def _strip_external_component_definitions(jsx: str) -> str:
    """Remove LLM-generated SignatureField/LogoUploader definitions.

    The rendering environments (JsxPreview iframe, template_preview.html)
    provide their own implementations. Duplicate ``const`` declarations
    cause Babel/Sucrase compilation errors (blank page).
    """
    lines = jsx.split("\n")
    cleaned: list[str] = []
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith(_EXTERNAL_COMPONENT_PREFIXES):
            label = stripped[:40]
            # Skip the entire function body via brace-depth tracking
            depth = lines[i].count("{") - lines[i].count("}")
            i += 1
            while i < len(lines) and depth > 0:
                depth += lines[i].count("{") - lines[i].count("}")
                i += 1
            # Skip trailing blank lines
            while i < len(lines) and lines[i].strip() == "":
                i += 1
            print(f"  [POST] Stripped external component: {label}...")
            continue
        cleaned.append(lines[i])
        i += 1
    return "\n".join(cleaned)


# ---------------------------------------------------------------------------
# Footer contact bar injection — deterministic fallback when LLM drops it
# ---------------------------------------------------------------------------

# Company contact field keys from ClaudeNormalizeOutput → display labels
_COMPANY_CONTACT_LABELS: Dict[str, str] = {
    "company_address": "地址",
    "company_phone": "電話",
    "company_fax": "傳真",
    "company_email": "Email",
}


def _ensure_footer_contact_bar(
    jsx: str,
    props_schema: Dict[str, Any],
    parsed_data: Optional[Dict[str, Any]],
) -> str:
    """Inject a footer contact bar if the LLM dropped it.

    Step 0: Extract non-empty company contact fields from parsed_data,
            falling back to props_schema constant defaults if parsed_data
            doesn't have them (e.g. XLSX pipeline).
    Step 1: Check if JSX already contains the footer contact bar.
    Step 2: Build and inject the contact bar if missing.

    Values are hardcoded text (static labels, not {props.field} references)
    matching the templatize prompt's "STATIC LABELS" instruction.
    """
    # Step 0 — Collect non-empty company contact fields
    # Source 1: parsed_data (from PDF/normalize pipeline)
    footer_fields: Dict[str, str] = {}
    if parsed_data:
        for key, label in _COMPANY_CONTACT_LABELS.items():
            value = parsed_data.get(key)
            if value and isinstance(value, str) and value.strip():
                footer_fields[key] = value.strip()

    # Source 2: props_schema constant defaults (fallback for XLSX pipeline
    # where parsed_data doesn't contain company contact fields)
    if not footer_fields:
        properties = props_schema.get("properties", {})
        for key, label in _COMPANY_CONTACT_LABELS.items():
            prop = properties.get(key, {})
            if prop.get("source") in ("constant", "boilerplate"):
                value = prop.get("default")
                if value and isinstance(value, str) and value.strip() \
                        and not (value.startswith("{{") and value.endswith("}}")):
                    footer_fields[key] = value.strip()
        if footer_fields:
            print(f"  [POST] Footer contact bar: found {len(footer_fields)} field(s) from schema constants (fallback)")

    if not footer_fields:
        print("  [POST] Footer contact bar: no company contact fields in parsed_data or schema, skipping")
        return jsx

    # Also ensure company contact fields are in props_schema as constants
    properties = props_schema.setdefault("properties", {})
    for key, value in footer_fields.items():
        if key not in properties:
            properties[key] = {
                "type": "string",
                "default": value,
                "source": "constant",
                "x-static": True,
            }
            print(f"  [POST] Injected schema prop: {key} (constant)")

    # Step 1 — Check if footer contact bar already exists
    if 'data-layout-id="footer_contact"' in jsx:
        print("  [POST] Footer contact bar already present (data-layout-id), skipping injection")
        return jsx

    # Also check if the actual extracted values appear literally in the JSX
    # (the LLM may have rendered them without our data-layout-id marker)
    values_found = sum(1 for v in footer_fields.values() if v in jsx)
    if values_found >= len(footer_fields) and values_found > 0:
        print(f"  [POST] Footer contact bar: {values_found}/{len(footer_fields)} values already in JSX, skipping injection")
        return jsx

    # Step 2 — Build and inject the contact bar
    spans = []
    for key, value in footer_fields.items():
        label = _COMPANY_CONTACT_LABELS.get(key, key)
        spans.append(f'<span>{label}：{value}</span>')

    contact_bar = (
        '\n        <div data-layout-id="footer_contact" '
        'style={{ marginTop: "24px", paddingTop: "16px", borderTop: "1px solid #e5e7eb", '
        'display: "flex", justifyContent: "center", gap: "32px", fontSize: "10px", color: "#6b7280", flexWrap: "wrap" }}>\n'
        + "\n".join(f"          {s}" for s in spans)
        + "\n        </div>"
    )

    # Inject before </footer> if it exists, otherwise before the last </div>
    if "</footer>" in jsx:
        jsx = jsx.replace("</footer>", contact_bar + "\n      </footer>", 1)
        print(f"  [POST] Injected footer contact bar ({len(footer_fields)} fields) before </footer>")
    else:
        # Find last </div> (root container close)
        last_div_idx = jsx.rfind("</div>")
        if last_div_idx > 0:
            jsx = jsx[:last_div_idx] + contact_bar + "\n    " + jsx[last_div_idx:]
            print(f"  [POST] Injected footer contact bar ({len(footer_fields)} fields) before root </div>")
        else:
            print("  [POST] Could not find injection point for footer contact bar")

    return jsx


def post_process_template_payload(
    template_jsx: str,
    props_schema: Dict[str, Any],
    layout_metadata: Optional[Dict[str, Any]] = None,
    table_schema=None,
    numbering_rules: Optional[Dict[str, Any]] = None,
    parsed_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    template_jsx = template_jsx or ""
    props_schema = props_schema or {}

    print("\n" + "=" * 70)
    print("[POST-PROCESS AUDIT] Starting section-by-section post-processing")
    print("=" * 70)
    prop_keys = list((props_schema or {}).get("properties", {}).keys())
    print(f"  Input props: {prop_keys}")
    print(f"  parsed_data available: {parsed_data is not None}")
    if parsed_data:
        for k in ("company_name", "company_address", "company_phone", "company_fax", "company_email"):
            v = parsed_data.get(k)
            if v:
                print(f"    parsed_data.{k} = {v!r}")

    # Strip ES module import/export lines — the JSX runs in a self-contained
    # iframe with all dependencies (React, SignatureField, etc.) pre-loaded,
    # so import/export statements break Sucrase compilation.
    template_jsx = re.sub(r'^import\s+.*;\s*\n?', '', template_jsx, flags=re.MULTILINE)
    template_jsx = re.sub(r'^export\s+default\s+\w+;\s*\n?', '', template_jsx, flags=re.MULTILINE)

    # Strip LLM-generated external component definitions (SignatureField,
    # LogoUploader).  The rendering environments (JsxPreview iframe,
    # template_preview.html) provide their own implementations; duplicate
    # `const` declarations cause Babel/Sucrase compilation errors.
    template_jsx = _strip_external_component_definitions(template_jsx)

    # Strip hallucinated colors before any other transforms
    template_jsx = _sanitize_colors(template_jsx, layout_metadata)
    template_jsx = _strip_redundant_tailwind(template_jsx)
    template_jsx = _strip_root_font_weight(template_jsx)
    template_jsx = _ensure_root_bottom_padding(template_jsx)
    template_jsx = _ensure_footer_spacing(template_jsx)
    template_jsx = _fix_footer_contact_position(template_jsx)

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
        if not injected and "const Template" in line and "=> {" in line:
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

    # Repair asymmetric dual-signature footers (inject missing SignatureField pads)
    template_jsx = _repair_asymmetric_signatures(template_jsx)

    # Fix direct mutation patterns and setProps object form
    template_jsx = _fix_item_mutation_pattern(template_jsx)
    template_jsx = _fix_setprops_object_form(template_jsx)
    template_jsx = _strip_data_field_ternaries(template_jsx)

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

    print("\n--- [AUDIT §1] HEADER: Marking static company_* props ---")
    if "properties" in props_schema:
        static_keys_found = set()
        for key in props_schema["properties"]:
            if _is_static_company_field(key):
                prop = props_schema["properties"][key]
                prop["source"] = "constant"
                prop["x-static"] = True
                static_keys_found.add(key)
                print(f"  ✓ {key} → constant (default={prop.get('default', '???')!r})")
        required = props_schema.get("required")
        if isinstance(required, list):
            props_schema["required"] = [
                key for key in required if key not in static_keys_found
            ]

        # Mark interactive as UI-state, not document data
        if "interactive" in props_schema.get("properties", {}):
            props_schema["properties"]["interactive"]["x-ui-state"] = True

    print("\n--- [AUDIT §2] META-INFO: Sanitizing schema defaults (placeholder vs keep) ---")
    props_schema = _sanitize_schema_defaults(props_schema)

    # Deterministically apply detected/confirmed numbering patterns to
    # document-number fields (exempt from the placeholder step above).
    props_schema = _apply_numbering_patterns(props_schema, numbering_rules)

    # Replace any remaining literal document-number values in JSX with prop refs
    template_jsx = _replace_detected_literals_in_jsx(
        template_jsx, numbering_rules, props_schema
    )

    print("\n--- [AUDIT §4] REMARKS: Auto-sizing textareas ---")
    template_jsx = _auto_size_textareas(template_jsx, props_schema)
    # Verify remarks kept as boilerplate
    remarks_prop = props_schema.get("properties", {}).get("remarks", {})
    if remarks_prop:
        r_default = remarks_prop.get("default", "")
        r_lines = r_default.count("\n") + 1 if isinstance(r_default, str) else 0
        print(f"  remarks: source={remarks_prop.get('source', '???')}, {r_lines} lines, default_len={len(r_default) if isinstance(r_default, str) else '?'}")

    print("\n--- [AUDIT §6] FOOTER: Injecting contact bar ---")
    template_jsx = _ensure_footer_contact_bar(template_jsx, props_schema, parsed_data)

    print("\n--- [AUDIT §5] SIGNATURES: Normalizing ---")
    props_schema = ensure_signature_schema(props_schema)
    template_jsx = normalize_signature_markup(template_jsx)
    sig_count = template_jsx.count("<SignatureField")
    print(f"  SignatureField count after normalize: {sig_count}")

    template_jsx = _replace_logo_placeholders(template_jsx)
    if "LogoUploader" in template_jsx:
        props_schema = ensure_logo_schema(props_schema)

    template_jsx = template_jsx.replace(
        'className="remarks"', 'className="remarks" style={{ whiteSpace: "pre-wrap" }}'
    )
    template_jsx = template_jsx.replace(
        'className="terms"', 'className="terms" style={{ whiteSpace: "pre-wrap" }}'
    )

    # Replace shadcn Table components with native HTML before normalization
    template_jsx = _replace_shadcn_table_components(template_jsx)

    # Step 7d: Deterministic table normalization
    template_jsx = _normalize_table_markup(template_jsx, table_schema)

    # Detect external component dependencies
    external_components = []
    if "SignatureField" in template_jsx:
        external_components.append("SignatureField")
    if "LogoUploader" in template_jsx:
        external_components.append("LogoUploader")
    if external_components:
        props_schema["x-external-components"] = external_components

    # --- Final audit summary ---
    print("\n" + "=" * 70)
    print("[POST-PROCESS AUDIT] Final summary")
    print("=" * 70)
    final_props = props_schema.get("properties", {})
    for k, v in final_props.items():
        if isinstance(v, dict) and v.get("type") == "string":
            src = v.get("source", "extract")
            default = v.get("default", "")
            is_placeholder = isinstance(default, str) and default.startswith("{{")
            static = v.get("x-static", False)
            status = "CONSTANT" if static else ("PLACEHOLDER" if is_placeholder else f"KEPT({src})")
            preview = (default[:50] + "...") if isinstance(default, str) and len(default) > 50 else default
            print(f"  {k:30s} → {status:12s}  default={preview!r}")
    has_footer = 'data-layout-id="footer_contact"' in template_jsx
    sig_count = template_jsx.count("<SignatureField")
    minh_match = re.search(r'class(?:Name)?="[^"]*remarks[^"]*min-h-\[(\d+)px\]', template_jsx)
    remarks_h = minh_match.group(1) if minh_match else "default"
    print(f"\n  Footer contact bar: {'PRESENT' if has_footer else 'MISSING'}")
    print(f"  SignatureField count: {sig_count}")
    print(f"  Remarks textarea min-h: {remarks_h}px")

    import json as _json
    print("\n--- [AUDIT] Final props_schema output ---")
    print(_json.dumps(props_schema, ensure_ascii=False, indent=2))
    print("=" * 70 + "\n")

    return {
        "template_jsx": template_jsx,
        "props_schema": props_schema,
    }


