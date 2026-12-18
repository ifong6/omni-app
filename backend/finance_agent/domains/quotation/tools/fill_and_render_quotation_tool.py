"""FINAL creation step: fill the client's quotation template with the saved
quotation and return the rendered document for UI display.

Replaces output_quotation_info_for_ui. The saved quotation (TinyDB) is the
source of truth; the template comes from template_storage/quotation. Template
selection prefers a template whose file name contains the client's name, then
falls back to the active/first template (V3TemplateService).
"""

import re
from typing import Any, Dict, List, Optional

from finance_agent.services.template_service_v3 import V3TemplateService
from storage.tinydb_quotation_store import quotation_db

_PLACEHOLDER_RE = re.compile(r"^\{\{.*\}\}$")

# Template schemas name customer fields with slight variations; map each
# canonical value onto any matching schema property so different templates
# still get filled.
_FIELD_ALIASES = {
    "customer_name": ("customer_name", "client_name"),
    "customer_address": ("customer_address", "client_address"),
    "customer_phone": ("customer_phone", "client_phone"),
    "quotation_number": ("quotation_number", "quotation_no", "quo_no"),
    "quotation_date": ("quotation_date", "date", "date_issued"),
    "project_name": ("project_name",),
    "items": ("items", "project_items"),
    "total_amount": ("total_amount",),
    "currency": ("currency",),
}


def _parse_quotation_no(tool_input: Any) -> str:
    if isinstance(tool_input, dict):
        quotation_no = tool_input.get("quotation_no") or tool_input.get("quo_no") or ""
    else:
        quotation_no = str(tool_input or "")
    return quotation_no.strip().strip('"').strip("'")


def _build_ui_data(quotation_no: str, items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Flat quotation dict (same shape output_quotation_info_for_ui returned)."""
    first = items[0]
    project_items = []
    for i, rec in enumerate(items, start=1):
        quantity = rec.get("quantity") or 1
        subtotal = rec.get("sub_amount") or 0
        project_items.append({
            "no": i,
            "content": rec.get("project_item_description"),
            "quantity": quantity,
            "unit": rec.get("unit"),
            "unit_price": (subtotal / quantity) if quantity else subtotal,
            "subtotal": subtotal,
        })

    return {
        "quotation_no": quotation_no,
        "revision": first.get("revision"),
        "date": first.get("date_issued"),
        "project_name": first.get("project_name"),
        "client_name": first.get("client_name"),
        "client_address": first.get("client_address"),
        "client_phone": first.get("client_phone"),
        "project_items": project_items,
        "total_amount": first.get("total_amount"),
        "currency": first.get("currency"),
    }


def _extract_schema_defaults(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Pull default values out of the template schema (mirrors the frontend's
    extractDefaults) so props the quotation doesn't cover keep their template
    values instead of rendering as raw {{placeholder}} tokens."""
    defaults: Dict[str, Any] = {}
    for key, prop in (schema.get("properties") or {}).items():
        if isinstance(prop, dict) and "default" in prop:
            defaults[key] = prop["default"]
    return defaults


def _strip_leftover_placeholders(data: Dict[str, Any]) -> Dict[str, Any]:
    """Blank out any remaining '{{...}}' string defaults — a final document
    should show empty fields (e.g. unsigned signature dates), not tokens."""
    cleaned = {}
    for key, value in data.items():
        if isinstance(value, str) and _PLACEHOLDER_RE.match(value.strip()):
            cleaned[key] = ""
        else:
            cleaned[key] = value
    return cleaned


def _build_template_data(
    schema: Dict[str, Any],
    quotation_no: str,
    items: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Merge schema defaults with the saved quotation values, keyed to the
    selected template's own property names."""
    first = items[0]
    template_items = [
        {
            "id": str(rec.get("id") or idx),
            "description": rec.get("project_item_description") or "",
            "quantity": rec.get("quantity") or 1,
            "unit": rec.get("unit") or "",
            "unit_price": (
                (rec.get("sub_amount") or 0) / rec["quantity"]
                if rec.get("quantity") else (rec.get("sub_amount") or 0)
            ),
            "discount": 0,
        }
        for idx, rec in enumerate(items, start=1)
    ]

    values = {
        "customer_name": first.get("client_name") or "",
        "customer_address": first.get("client_address") or "",
        "customer_phone": first.get("client_phone") or "",
        "quotation_number": quotation_no,
        "quotation_date": first.get("date_issued") or "",
        "project_name": first.get("project_name") or "",
        "items": template_items,
        "total_amount": first.get("total_amount"),
        "currency": first.get("currency") or "",
    }

    data = _extract_schema_defaults(schema)
    schema_props = schema.get("properties") or {}
    for canonical, value in values.items():
        aliases = _FIELD_ALIASES.get(canonical, (canonical,))
        matched = [a for a in aliases if a in schema_props]
        for key in (matched or [canonical]):
            data[key] = value

    return _strip_leftover_placeholders(data)


def fill_and_render_quotation_tool(tool_input: Any) -> Dict[str, Any]:
    """
    FINAL STEP of quotation creation: locate the client's quotation template,
    fill it with the quotation saved by create_quotation_in_db, and return the
    rendered document for UI display.

    Args:
        tool_input: The quotation number (e.g., "Q-JCP-25-01-1"), or a dict
            containing "quotation_no".

    Returns:
        dict: {
            "success": True,
            "quotation_no": "...",
            "template_name": "...",       # None if no template matched
            "doc_type": "quotation",
            "quotation_data": {...},      # flat quotation payload (legacy UI shape)
            "data": {...},                # template props (schema defaults + values)
            "jsx_code": "...",            # filled template JSX
        }
        or {"error": ...} if the quotation isn't found. If no template exists,
        success is still returned with jsx_code=None so the agent can finish.
    """
    quotation_no = _parse_quotation_no(tool_input)
    if not quotation_no:
        return {"error": "quotation_no is required"}

    items = quotation_db.find_items_by_quo_no(quotation_no)
    if not items:
        return {"error": f"Quotation '{quotation_no}' not found"}

    ui_data = _build_ui_data(quotation_no, items)
    # omni-staged.yaml -> quotation_fields.signed (derived from the signature).
    from api.services.quotation_document_service import is_signed
    ui_data["status"] = items[0].get("status")
    ui_data["signed"] = is_signed(quotation_no)
    client_name = ui_data.get("client_name") or ""

    service = V3TemplateService()
    filled: Optional[Dict[str, Any]] = None
    try:
        filled = service.fill_template(
            user_id="finance_agent",
            doc_type="quotation",
            data={},  # props-driven templates are hydrated client-side via `data`
            client_name=client_name,
        )
    except Exception as e:
        print(f"[ERROR][fill_and_render_quotation_tool] Template fill failed: {e}")

    if not filled:
        # Graceful degradation: quotation exists, template doesn't — the agent
        # can still confirm creation; UI just won't get a rendered preview.
        return {
            "success": True,
            "quotation_no": quotation_no,
            "template_name": None,
            "doc_type": "quotation",
            "quotation_data": ui_data,
            "signed": ui_data["signed"],
            "data": None,
            "jsx_code": None,
        }

    template_data = _build_template_data(filled["schema"], quotation_no, items)
    # Edits and signatures saved on this quotation's document (remarks,
    # company details, signature_map, signature dates) win over defaults.
    from api.services.quotation_document_service import apply_overrides
    template_data = apply_overrides(quotation_no, template_data)

    return {
        "success": True,
        "quotation_no": quotation_no,
        "template_name": filled["template_name"],
        "doc_type": "quotation",
        "quotation_data": ui_data,
        "signed": ui_data["signed"],
        "data": template_data,
        "jsx_code": filled["jsx_code"],
    }
