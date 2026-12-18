"""FINAL invoice-creation step: fill the client's invoice template with the
saved invoice and return the rendered document for UI display.

Mirrors fill_and_render_quotation_tool — the saved invoice (TinyDB) is the
source of truth; the template comes from template_storage/invoice.
"""

from typing import Any, Dict, Optional

from finance_agent.services.template_service_v3 import V3TemplateService
# Generic schema helpers shared with the quotation renderer
from finance_agent.domains.quotation.tools.fill_and_render_quotation_tool import (
    _extract_schema_defaults,
    _strip_leftover_placeholders,
)
from storage.tinydb_invoice_store import invoice_db


def _parse_invoice_no(tool_input: Any) -> str:
    if isinstance(tool_input, dict):
        inv_no = tool_input.get("invoice_no") or tool_input.get("inv_no") or ""
    else:
        inv_no = str(tool_input or "")
    return inv_no.strip().strip('"').strip("'")


def fill_and_render_invoice_tool(tool_input: Any) -> Dict[str, Any]:
    """
    Fill the invoice template with a saved invoice and render it for the UI.

    Input: the invoice number (e.g. "INV-JCP-26-02-1"), or {"invoice_no": ...}.

    Returns {success, invoice_no, template_name, doc_type: "invoice",
    invoice_data, data, jsx_code} or {"error": ...}. If no template exists,
    success is still returned with jsx_code=None.
    """
    invoice_no = _parse_invoice_no(tool_input)
    if not invoice_no:
        return {"error": "invoice_no is required"}

    items = invoice_db.find_items_by_inv_no(invoice_no)
    if not items:
        return {"error": f"Invoice '{invoice_no}' not found"}

    first = items[0]
    client_name = first.get("client_name") or ""

    template_items = [
        {
            "id": str(rec.get("id") or idx),
            "sequence": idx,
            "description": rec.get("description") or "",
            "quantity": rec.get("quantity") or 1,
            "unit": rec.get("unit") or "",
            "unit_price": rec.get("unit_price") or 0,
            "discount": rec.get("discount") or 0,
            "amount": rec.get("amount") or 0,
        }
        for idx, rec in enumerate(items, start=1)
    ]

    invoice_data = {
        "invoice_no": invoice_no,
        "quo_ref": first.get("quo_ref"),
        "date": first.get("date_issued"),
        "client_name": client_name,
        "client_address": first.get("client_address"),
        "client_phone": first.get("client_phone"),
        "project_name": first.get("project_name"),
        "items": template_items,
        "total_amount": first.get("total_amount"),
        "currency": first.get("currency"),
    }

    service = V3TemplateService()
    filled: Optional[Dict[str, Any]] = None
    try:
        filled = service.fill_template(
            user_id="finance_agent",
            doc_type="invoice",
            data={},  # props-driven templates are hydrated client-side via `data`
            client_name=client_name,
        )
    except Exception as e:
        print(f"[ERROR][fill_and_render_invoice_tool] Template fill failed: {e}")

    if not filled:
        return {
            "success": True,
            "invoice_no": invoice_no,
            "template_name": None,
            "doc_type": "invoice",
            "invoice_data": invoice_data,
            "data": None,
            "jsx_code": None,
        }

    schema = filled["schema"]
    data = _extract_schema_defaults(schema)
    values = {
        "customer_name": client_name,
        "customer_address": first.get("client_address") or "",
        "customer_phone": first.get("client_phone") or "",
        "invoice_number": invoice_no,
        "invoice_date": first.get("date_issued") or "",
        "project_name": first.get("project_name") or "",
        "items": template_items,
        "total_amount": first.get("total_amount"),
        "currency": first.get("currency") or "",
    }
    schema_props = schema.get("properties") or {}
    for key, value in values.items():
        if key in schema_props or key in data:
            data[key] = value
    data = _strip_leftover_placeholders(data)

    return {
        "success": True,
        "invoice_no": invoice_no,
        "template_name": filled["template_name"],
        "doc_type": "invoice",
        "invoice_data": invoice_data,
        "data": data,
        "jsx_code": filled["jsx_code"],
    }
