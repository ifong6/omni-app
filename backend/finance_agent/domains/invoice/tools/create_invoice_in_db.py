"""Save an invoice to the local store (one record per line item).

Items normally come from the scope-confirmed quotation data in the agent's
[PRE-EXTRACTED CONTEXT] — already shaped as
{id?, sequence?, description, quantity, unit, unit_price, discount?, amount?}.
"""

from datetime import date
from typing import Any

from finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from finance_agent.services import payment_terms
from util_services import language
from storage.tinydb_invoice_store import invoice_db
from storage.tinydb_quotation_store import quotation_db


def create_invoice_in_db(tool_input: Any) -> dict:
    """
    Save the invoice. Input (JSON dict):
      {
        "invoice_no": "INV-JCP-26-02-1",           (required)
        "items": [{description, quantity, unit, unit_price, discount, amount}, ...],  (required)
        "quotation_no": "Q-JCP-26-02-1",           (optional source quote)
        "client_name": "...", "client_address": "...", "client_phone": "...",
        "project_name": "...", "currency": "MOP"     (optional; defaults from source quote)
        "due_date": "YYYY-MM-DD" or "due_days": 60   (optional: the deadline the user gave;
                                                      else payment_terms.default_days)
      }

    Returns {"success": True, "invoice_no": ..., "items_inserted": n, "total_amount": ...}
    """
    try:
        params = parse_tool_input(
            tool_input,
            required_keys=["invoice_no", "items"],
            tool_name="create_invoice_in_db",
        )

        invoice_no = str(params["invoice_no"]).strip()
        items = params.get("items") or []
        if not isinstance(items, list) or not items:
            return {"error": "items must be a non-empty list"}

        quo_ref = params.get("quotation_no") or params.get("quo_no")
        source = quotation_db.find_items_by_quo_no(quo_ref)[0] if quo_ref and quotation_db.find_items_by_quo_no(quo_ref) else {}

        client_name = params.get("client_name") or source.get("client_name") or ""
        client_address = params.get("client_address") or source.get("client_address") or ""
        client_phone = params.get("client_phone") or source.get("client_phone") or ""
        project_name = params.get("project_name") or source.get("project_name") or ""
        currency = params.get("currency") or source.get("currency") or "MOP"

        issued = date.today()
        due, used_default = payment_terms.due_date(issued, params.get("due_date"), params.get("due_days"))

        records = []
        total = 0.0
        for i, item in enumerate(items, start=1):
            qty = float(item.get("quantity") or 1)
            unit_price = float(item.get("unit_price") or 0)
            amount = float(item.get("amount") or (qty * unit_price))
            total += amount
            records.append({
                "inv_no": invoice_no,
                "quo_ref": quo_ref,
                "date_issued": issued.isoformat(),
                "due_date": due.isoformat(),
                "client_name": client_name,
                "client_address": client_address,
                "client_phone": client_phone,
                "project_name": project_name,
                "description": item.get("description") or "",
                "quantity": qty,
                "unit": item.get("unit") or "",
                "unit_price": unit_price,
                "discount": item.get("discount") or 0,
                "amount": amount,
                "currency": currency,
            })
        for rec in records:
            rec["total_amount"] = total

        inserted = invoice_db.insert_items(records)
        # Issuing an invoice means its quotation went out: mark it sent.
        from api.services.document_chain_service import on_invoice_created
        on_invoice_created(invoice_no)
        return {
            "success": True,
            "invoice_no": invoice_no,
            "items_inserted": len(inserted),
            "total_amount": total,
            "currency": currency,
            "due_date": due.isoformat(),
            # Say this in the reply, so the user can change it.
            "payment_terms": payment_terms.mention(due, used_default, language.active_reply_language()),
        }

    except (ValueError, ToolInputError) as e:
        return {"error": str(e)}
    except Exception as e:
        print(f"[ERROR][create_invoice_in_db] {e}")
        return {"error": f"Unexpected error creating invoice: {e}"}
