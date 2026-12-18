"""Quotation lifecycle status transitions.

Single write path for changing a quotation's status (CREATED -> ISSUED ->
ACCEPTED). ISSUED = sent to the client; ACCEPTED = the client signed it back
(「客戶已簽回」). Our own signature is separate: the `signed` flag. Both the dashboard's REST endpoint (main_server.py) and the finance
agent's chat tool (update_quotation_status_tool.py) call `set_quotation_status`
so there is exactly one place that validates and applies a transition.
"""

from typing import Any, Dict

from finance_agent.utils.constants import ErrorMessages, QuotationStatus
from storage.tinydb_quotation_store import quotation_db
from util_services.prompt_registry import quotation_signed_rule


VALID_TRANSITIONS = {
    QuotationStatus.CREATED.value: {QuotationStatus.ISSUED.value, QuotationStatus.ACCEPTED.value},
    QuotationStatus.ISSUED.value: {QuotationStatus.ACCEPTED.value},
}


def set_quotation_status(identifier: str, new_status: str) -> Dict[str, Any]:
    """Transition a quotation's status.

    Args:
        identifier: quo_no (e.g. "Q-JCP-26-02-1") or job_no (e.g. "JCP-26-02-1"),
            resolved to the job's latest quotation.
        new_status: One of QuotationStatus's values — in practice "ISSUED"
            (sent to client) or "ACCEPTED" (client signed).

    Returns:
        {"success": True, "quo_no": ..., "status": ..., "items_updated": N}
        or {"error": "..."}.
    """
    quo_no = quotation_db.resolve_quo_no(identifier)
    if not quo_no:
        return {"error": ErrorMessages.RECORD_NOT_FOUND.format(
            tool="set_quotation_status", entity="quotation", field="quo_no", value=identifier
        )}

    valid_values = {s.value for s in QuotationStatus}
    if new_status not in valid_values:
        return {"error": ErrorMessages.INVALID_QUOTATION_STATUS.format(value=new_status)}

    # When the YAML ties a status to our signature, that status is never set by hand.
    if quotation_signed_rule().on_true_status and new_status == quotation_signed_rule().on_true_status:
        return {"error": (
            f"{quo_no} is marked signed automatically once the company representative "
            "signs it in the app (quotation Preview -> Summary -> Signatures). "
            "It can't be marked as signed by hand."
        )}

    current_status = quotation_db.resolve_current_status(quo_no)
    if new_status not in VALID_TRANSITIONS.get(current_status, set()):
        return {"error": (
            f"Cannot change {quo_no} from '{current_status}' to '{new_status}'. "
            f"Allowed next status(es) from '{current_status}': "
            f"{sorted(VALID_TRANSITIONS.get(current_status, set())) or 'none'}."
        )}

    rows = quotation_db.update_items(quo_no, {"status": new_status})
    return {"success": True, "quo_no": quo_no, "status": new_status, "items_updated": len(rows)}
