"""Footer contact bar injection + position fix."""

import re
from typing import Any, Dict, Optional


_COMPANY_CONTACT_LABELS: Dict[str, str] = {
    "company_address": "地址",
    "company_phone": "電話",
    "company_fax": "傳真",
    "company_email": "Email",
}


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

    # Replace justify-between -> justify-center gap-8 and drop narrow px-*
    # padding on the same footer bar so body padding is inherited instead.
    jsx = re.sub(
        r'(mt-8\s+flex\s+)justify-between(\s+text-xs\s+)px-\d+',
        r'\1justify-center gap-8\2',
        jsx,
    )
    print("  [POST] Fixed footer contact bar: removed fixed positioning, adjusted spacing")
    return jsx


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
