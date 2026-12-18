"""Keep the quotation → invoice → receipt chain consistent.

A later document can only exist once the earlier one has gone out, so creating it
moves the earlier one forward (never back):

    invoice issued from a quotation  → the quotation is at least ISSUED (sent)
    receipt recorded for an invoice  → the invoice is at least ISSUED (sent)
                                       (and so is the invoice's quotation)

ACCEPTED (signed) is not implied: it follows the company representative's
signature (omni-staged.yaml -> quotation_fields.signed). Cardinality doesn't
matter — one quotation can have several invoices (partial billing) and one
invoice several receipts (instalments); the first of each advances its parent.
"""

import logging
from typing import Dict, List

from storage.tinydb_invoice_store import invoice_db
from storage.tinydb_quotation_store import quotation_db

logger = logging.getLogger(__name__)


def mark_quotation_sent(quo_no: str) -> bool:
    """CREATED → ISSUED; anything later is left alone. True if it changed."""
    from api.services.quotation_status_service import set_quotation_status
    if not quo_no or quotation_db.resolve_current_status(quo_no) != "CREATED":
        return False
    result = set_quotation_status(quo_no, "ISSUED")
    if result.get("error"):
        logger.warning("[chain] couldn't mark %s sent: %s", quo_no, result["error"])
        return False
    logger.info("[chain] %s marked sent (an invoice was issued from it)", quo_no)
    return True


def mark_invoice_sent(inv_no: str) -> bool:
    """CREATED → ISSUED; anything later is left alone. True if it changed."""
    rows = invoice_db.find_items_by_inv_no(inv_no) if inv_no else []
    if not rows or (rows[0].get("status") or "CREATED").upper() != "CREATED":
        return False
    invoice_db.set_status(inv_no, "ISSUED")
    logger.info("[chain] %s marked sent (a payment was received for it)", inv_no)
    return True


def on_invoice_created(inv_no: str) -> None:
    rows = invoice_db.find_items_by_inv_no(inv_no)
    if rows:
        mark_quotation_sent(rows[0].get("quo_ref") or "")


def on_receipt_created(inv_no: str) -> None:
    if not inv_no:
        return
    if inv_no.upper().startswith("Q-"):   # paid straight against a quotation
        mark_quotation_sent(inv_no)
        return
    mark_invoice_sent(inv_no)
    on_invoice_created(inv_no)


def backfill() -> Dict[str, List[str]]:
    """Apply the rule to documents created before it existed."""
    from storage.tinydb_receipt_store import receipt_db
    changed: Dict[str, List[str]] = {"invoices": [], "quotations": []}
    for r in receipt_db.list_all():
        inv = r.get("inv_ref") or ""
        if inv and not inv.upper().startswith("Q-") and mark_invoice_sent(inv):
            changed["invoices"].append(inv)
    for inv in invoice_db.distinct_invoices():
        quo = inv.get("quo_ref") or ""
        if mark_quotation_sent(quo):
            changed["quotations"].append(quo)
    return changed
