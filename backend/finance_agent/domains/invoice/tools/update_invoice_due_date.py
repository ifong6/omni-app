"""Change when the client must pay an invoice (the user overriding the default deadline Omni stated)."""

from datetime import date
from typing import Any

from finance_agent.services import payment_terms
from util_services import language
from finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from storage.tinydb_invoice_store import invoice_db


def update_invoice_due_date(tool_input: Any) -> dict:
    """Input JSON: {"invoice_no": "INV-JCP-26-02-1", "due_date": "YYYY-MM-DD"} or {..., "due_days": 60}
    (days counted from the invoice date). Returns {"success", "invoice_no", "due_date", "payment_terms"}."""
    try:
        params = parse_tool_input(tool_input, required_keys=["invoice_no"], tool_name="update_invoice_due_date")
        inv_no = str(params["invoice_no"]).strip().upper()
        rows = invoice_db.find_items_by_inv_no(inv_no)
        if not rows:
            return {"error": f"No invoice {inv_no}."}
        if not (params.get("due_date") or params.get("due_days")):
            return {"error": "Give due_date (YYYY-MM-DD) or due_days."}
        issued = str(rows[0].get("date_issued") or date.today().isoformat())[:10]
        due, _ = payment_terms.due_date(date.fromisoformat(issued), params.get("due_date"), params.get("due_days"))
        invoice_db.set_due_date(inv_no, due.isoformat())
        return {"success": True, "invoice_no": inv_no, "due_date": due.isoformat(),
                "payment_terms": payment_terms.mention(due, False, language.active_reply_language())}
    except (ValueError, ToolInputError) as e:
        return {"error": str(e)}
