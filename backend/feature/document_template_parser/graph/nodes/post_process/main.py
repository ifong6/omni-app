"""Post-process orchestrator — the main pipeline entry point."""

import re
from typing import Any, Dict, Optional

from .colors import _sanitize_colors
from .styling import (
    _strip_redundant_tailwind,
    _strip_root_font_weight,
    _ensure_root_bottom_padding,
    _ensure_footer_spacing,
)
from .jsx_fixes import (
    _fix_item_mutation_pattern,
    _fix_setprops_object_form,
    _strip_data_field_ternaries,
)
from .textarea import _auto_size_textareas
from .signatures import (
    _repair_asymmetric_signatures,
    _replace_logo_placeholders,
    normalize_signature_markup,
    ensure_signature_schema,
    ensure_logo_schema,
)
from .tables import (
    FORMAT_CURRENCY_HELPER,
    _replace_shadcn_table_components,
    _normalize_table_markup,
)
from .schema import (
    _is_static_company_field,
    _sanitize_schema_defaults,
    _apply_numbering_patterns,
    _replace_detected_literals_in_jsx,
)
from .footer import _fix_footer_contact_position, _ensure_footer_contact_bar
from .components import _strip_external_component_definitions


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

    # Normalize component name to "Template" — the JsxPreview iframe and
    # downstream helpers all expect `const Template = ...`.  LLMs sometimes
    # use "Document", "Receipt", "Invoice", etc.
    template_jsx = re.sub(
        r'\bconst\s+(?!Template\b|formatCurrency\b|SignatureField\b|LogoUploader\b)([A-Z][A-Za-z0-9]*)\s*=\s*\(\s*\{\s*props\s*,\s*setProps\s*\}\s*\)\s*=>\s*\{',
        r'const Template = ({ props, setProps }) => {',
        template_jsx,
        count=1,
    )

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

    print("\n--- [AUDIT \u00a71] HEADER: Marking static company_* props ---")
    if "properties" in props_schema:
        static_keys_found = set()
        for key in props_schema["properties"]:
            if _is_static_company_field(key):
                prop = props_schema["properties"][key]
                prop["source"] = "constant"
                prop["x-static"] = True
                static_keys_found.add(key)
                print(f"  \u2713 {key} \u2192 constant (default={prop.get('default', '???')!r})")
        required = props_schema.get("required")
        if isinstance(required, list):
            props_schema["required"] = [
                key for key in required if key not in static_keys_found
            ]

        # Mark interactive as UI-state, not document data
        if "interactive" in props_schema.get("properties", {}):
            props_schema["properties"]["interactive"]["x-ui-state"] = True

    print("\n--- [AUDIT \u00a72] META-INFO: Sanitizing schema defaults (placeholder vs keep) ---")
    props_schema = _sanitize_schema_defaults(props_schema)

    # Deterministically apply detected/confirmed numbering patterns to
    # document-number fields (exempt from the placeholder step above).
    props_schema = _apply_numbering_patterns(props_schema, numbering_rules)

    # Replace any remaining literal document-number values in JSX with prop refs
    template_jsx = _replace_detected_literals_in_jsx(
        template_jsx, numbering_rules, props_schema
    )

    print("\n--- [AUDIT \u00a74] REMARKS: Auto-sizing textareas ---")
    template_jsx = _auto_size_textareas(template_jsx, props_schema)
    # Verify remarks kept as boilerplate
    remarks_prop = props_schema.get("properties", {}).get("remarks", {})
    if remarks_prop:
        r_default = remarks_prop.get("default", "")
        r_lines = r_default.count("\n") + 1 if isinstance(r_default, str) else 0
        print(f"  remarks: source={remarks_prop.get('source', '???')}, {r_lines} lines, default_len={len(r_default) if isinstance(r_default, str) else '?'}")

    print("\n--- [AUDIT \u00a76] FOOTER: Injecting contact bar ---")
    template_jsx = _ensure_footer_contact_bar(template_jsx, props_schema, parsed_data)

    print("\n--- [AUDIT \u00a75] SIGNATURES: Normalizing ---")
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
            print(f"  {k:30s} \u2192 {status:12s}  default={preview!r}")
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
