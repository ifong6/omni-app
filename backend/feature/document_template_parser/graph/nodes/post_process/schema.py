"""Schema sanitization, numbering patterns, and static field detection."""

import re
from typing import Any, Dict, Optional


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
