"""Save a receipt to the local store (one record per receipt).

Receipt data is normally pre-seeded from the referenced invoice in the agent's
[PRE-EXTRACTED CONTEXT]; the agent passes it straight through.
"""

from datetime import date
from typing import Any

from finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from finance_agent.domains.receipt.utils.amount_to_chinese import amount_to_chinese
from storage.tinydb_receipt_store import receipt_db


def create_receipt_in_db(tool_input: Any) -> dict:
    """
    Save the receipt. Input (JSON dict):
      {
        "receipt_no": "REC-JCP-26-02-1",           (required)
        "received_from": "BBB建築工程有限公司",       (required)
        "amount_mop": "4500.00",                    (required)
        "invoice_number": "INV-JCP-26-02-1",        (the invoice this pays)
        "payment_for": "...", "project_name": "...",
        "amount_chinese": "...",                    (auto-derived if omitted)
        "bank_name": "", "check_number": "",        (blank — filled on the receipt)
        "date": "2026-07-20", "currency": "MOP"
      }
    Returns {"success": True, "receipt_no": ..., "amount_mop": ...}
    """
    try:
        params = parse_tool_input(
            tool_input,
            required_keys=["receipt_no", "received_from", "amount_mop"],
            tool_name="create_receipt_in_db",
        )

        amount_mop = str(params.get("amount_mop") or "").strip()
        amount_chinese = params.get("amount_chinese") or amount_to_chinese(amount_mop, params.get("currency") or "MOP")

        record = {
            "rec_no": str(params["receipt_no"]).strip(),
            "inv_ref": params.get("invoice_number") or params.get("inv_ref"),
            "date": params.get("date") or date.today().isoformat(),
            "received_from": params.get("received_from") or "",
            "project_name": params.get("project_name") or "",
            "payment_for": params.get("payment_for") or params.get("project_name") or "",
            "amount_mop": amount_mop,
            "amount_chinese": amount_chinese,
            "bank_name": params.get("bank_name") or "",
            "check_number": params.get("check_number") or "",
            "currency": params.get("currency") or "MOP",
        }
        saved = receipt_db.insert(record)
        # A payment for an invoice means the invoice (and its quotation) went out.
        from api.services.document_chain_service import on_receipt_created
        on_receipt_created(record.get("inv_ref") or "")
        return {
            "success": True,
            "receipt_no": saved["rec_no"],
            "amount_mop": saved["amount_mop"],
        }

    except (ValueError, ToolInputError) as e:
        return {"error": str(e)}
    except Exception as e:
        print(f"[ERROR][create_receipt_in_db] {e}")
        return {"error": f"Unexpected error creating receipt: {e}"}
