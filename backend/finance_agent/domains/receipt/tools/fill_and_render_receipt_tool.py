"""FINAL receipt step: fill the company's receipt template with the saved
receipt and return the rendered document for UI display.

Mirrors fill_and_render_invoice_tool — the saved receipt (TinyDB) is the source
of truth; the template comes from template_storage/receipt.
"""

from typing import Any, Dict, Optional

from finance_agent.services.template_service_v3 import V3TemplateService
from finance_agent.domains.quotation.tools.fill_and_render_quotation_tool import (
    _extract_schema_defaults,
    _strip_leftover_placeholders,
)
from storage.tinydb_receipt_store import receipt_db
from finance_agent.domains.receipt.utils.amount_to_chinese import amount_to_chinese


def _parse_receipt_no(tool_input: Any) -> str:
    if isinstance(tool_input, dict):
        rec_no = tool_input.get("receipt_no") or tool_input.get("rec_no") or ""
    else:
        rec_no = str(tool_input or "")
    return rec_no.strip().strip('"').strip("'")


def fill_and_render_receipt_tool(tool_input: Any) -> Dict[str, Any]:
    """
    Fill the receipt template with a saved receipt and render it for the UI.

    Input: the receipt number (e.g. "REC-JCP-26-02-1"), or {"receipt_no": ...}.

    Returns {success, receipt_no, template_name, doc_type: "receipt",
    receipt_data, data, jsx_code} or {"error": ...}.
    """
    receipt_no = _parse_receipt_no(tool_input)
    if not receipt_no:
        return {"error": "receipt_no is required"}

    rec = receipt_db.find_by_rec_no(receipt_no)
    if not rec:
        return {"error": f"Receipt '{receipt_no}' not found"}

    receipt_data = {
        "receipt_no": receipt_no,
        "inv_ref": rec.get("inv_ref"),
        "date": rec.get("date"),
        "received_from": rec.get("received_from"),
        "project_name": rec.get("project_name"),
        "payment_for": rec.get("payment_for"),
        "amount_mop": rec.get("amount_mop"),
        "amount_chinese": rec.get("amount_chinese"),
        "currency": rec.get("currency"),
    }

    service = V3TemplateService()
    filled: Optional[Dict[str, Any]] = None
    try:
        # The receipt template belongs to the issuing company (not the client),
        # so this falls back to the active/first receipt template.
        filled = service.fill_template(
            user_id="finance_agent",
            doc_type="receipt",
            data={},
            client_name=rec.get("received_from") or "",
        )
    except Exception as e:
        print(f"[ERROR][fill_and_render_receipt_tool] Template fill failed: {e}")

    if not filled:
        return {
            "success": True,
            "receipt_no": receipt_no,
            "template_name": None,
            "doc_type": "receipt",
            "receipt_data": receipt_data,
            "data": None,
            "jsx_code": None,
        }

    schema = filled["schema"]
    data = _extract_schema_defaults(schema)
    values = {
        "received_from": rec.get("received_from") or "",
        "amount_mop": rec.get("amount_mop") or "",
        "amount_chinese": (amount_to_chinese(rec.get("amount_mop"), rec.get("currency") or "MOP")
                           or rec.get("amount_chinese") or ""),
        "invoice_number": rec.get("inv_ref") or "",
        "payment_for": rec.get("payment_for") or "",
        "date": rec.get("date") or "",
        "bank_name": rec.get("bank_name") or "",
        "check_number": rec.get("check_number") or "",
    }
    schema_props = schema.get("properties") or {}
    for key, value in values.items():
        if key in schema_props or key in data:
            data[key] = value
    data = _strip_leftover_placeholders(data)

    return {
        "success": True,
        "receipt_no": receipt_no,
        "template_name": filled["template_name"],
        "doc_type": "receipt",
        "receipt_data": receipt_data,
        "data": data,
        "jsx_code": filled["jsx_code"],
    }
