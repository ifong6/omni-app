"""History lookup — resolve which quotation a request refers to and fetch it.

Used by info_extractor (invoice/receipt seeding + scope confirmation) and exposed
as a react-agent tool, so "issue an invoice for BBB建築工程有限公司" finds that
client's latest quotation deterministically — no reliance on LLM field extraction.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from storage.tinydb_quotation_store import quotation_db

logger = logging.getLogger(__name__)

# A quotation number like "Q-JCP-26-02-1" (legacy "Q-JCP-26-02-1" also
# accepted); a job number like "JCP-26-02-1". Quotation matching runs before
# job matching, so the Q- prefix disambiguates the shared numeric tail.
QUO_NO_RE = re.compile(r"Q-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*-q?\d+", re.IGNORECASE)
JOB_NO_RE = re.compile(r"\b[A-Za-z]{2,}-\d{2,}-\d{2,}-\d+\b")


def _norm(s: str) -> str:
    return "".join((s or "").split()).lower()


def find_client_in_text(text: str) -> Optional[str]:
    """Scan the known client names (from the quotation store) for one that
    appears in the text. Longest match wins so a superset name isn't shadowed
    by a shorter one it contains."""
    hay = _norm(text)
    if not hay:
        return None
    best: Optional[str] = None
    for row in quotation_db.distinct_quotations():
        name = row.get("client_name") or ""
        needle = _norm(name)
        if needle and needle in hay and (best is None or len(needle) > len(_norm(best))):
            best = name
    return best


def find_quo_no_by_project_in_text(text: str) -> Optional[str]:
    """Latest quotation whose project name appears in the text (spaces and
    case ignored; the longest project name wins). distinct_quotations is
    newest-first, so the first quotation of the best project is its latest."""
    hay = _norm(text)
    if not hay:
        return None
    best_len, best_quo = 0, None
    for row in quotation_db.distinct_quotations():
        needle = _norm(row.get("project_name") or "")
        if len(needle) >= 4 and needle in hay and len(needle) > best_len:
            best_len, best_quo = len(needle), row.get("quo_no")
    return best_quo


def to_invoice_item(rec: Dict[str, Any], i: int) -> Dict[str, Any]:
    """Shape a stored quotation item into the invoice template's item columns."""
    qty = rec.get("quantity") or 1
    sub = rec.get("sub_amount") or 0
    return {
        "id": str(rec.get("id") or i),
        "sequence": i,
        "description": rec.get("project_item_description") or "",
        "quantity": qty,
        "unit": rec.get("unit") or "",
        "unit_price": (sub / qty) if qty else sub,
        "discount": 0,
        "amount": sub,
    }


def history_look_up(
    text: str,
    active_context: Optional[Dict[str, Any]] = None,
    client_hint: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Resolve the quotation a request refers to and return its saved data.

    Resolution priority: active page (active_quo_no) → explicit quo_no in text →
    job number in text (that job's latest quote) → the job page's quotation
    (active_job_no) → a known project name in the
    text → client_hint → a known client name in the text (their latest quote).
    Users rarely remember quotation numbers, so names are the normal path.

    Returns {quo_no, client_name, client_address, client_phone, project_name,
    items: [raw quotation records]} or None if nothing resolves.
    """
    quo_no: Optional[str] = (active_context or {}).get("active_quo_no")

    if not quo_no:
        m = QUO_NO_RE.search(text or "")
        if m:
            quo_no = m.group(0)

    if not quo_no:
        jm = JOB_NO_RE.search(text or "")
        if jm:
            base = jm.group(0).rsplit("-", 1)[0]  # JCP-26-02-1 -> JCP-26-02
            quo_nos = quotation_db.list_quo_nos_with_prefix(f"Q-{base}-")
            if quo_nos:
                quo_no = quo_nos[0]

    if not quo_no and (active_context or {}).get("active_job_no"):
        # On a job's page: that job's quotation, unless the text named another one.
        quo_no = quotation_db.resolve_quo_no(str(active_context["active_job_no"]))

    if not quo_no:
        quo_no = find_quo_no_by_project_in_text(text or "")

    if not quo_no and client_hint:
        quo_no = quotation_db.find_latest_quo_no_by_client(client_hint)

    if not quo_no:
        client = find_client_in_text(text or "")
        if client:
            quo_no = quotation_db.find_latest_quo_no_by_client(client)

    if not quo_no:
        return None

    items: List[Dict[str, Any]] = quotation_db.find_items_by_quo_no(quo_no)
    if not items:
        logger.info("[history_look_up] Quotation %s resolved but has no items", quo_no)
        return None

    first = items[0]
    result = {
        "quo_no": quo_no,
        "client_name": first.get("client_name"),
        "client_address": first.get("client_address"),
        "client_phone": first.get("client_phone"),
        "project_name": first.get("project_name"),
        "items": items,
    }
    logger.info("[history_look_up] Resolved %s (%s, %d items)", quo_no, result["client_name"], len(items))
    return result


def _client_in_text_from(rows: List[Dict[str, Any]], text: str) -> Optional[str]:
    """Longest known client name (from `rows`) appearing in the text."""
    hay = _norm(text)
    if not hay:
        return None
    best: Optional[str] = None
    for row in rows:
        needle = _norm(row.get("client_name") or "")
        if needle and needle in hay and (best is None or len(needle) > len(_norm(best))):
            best = row.get("client_name")
    return best


def look_up_payment_source(
    text: str,
    active_context: Optional[Dict[str, Any]] = None,
    client_hint: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Resolve what a receipt is paid against: the client's latest INVOICE
    (explicit inv#/job# in text → the job page → a project named in the text →
    client_hint → client name in text), falling
    back to the latest quotation. Returns {ref_no, received_from, project_name,
    amount, currency} or None."""
    # Local import avoids a module-load cycle (invoice store imports late).
    from storage.tinydb_invoice_store import invoice_db

    inv_no: Optional[str] = None
    m = re.search(r"INV-[A-Za-z0-9-]+", text or "", re.IGNORECASE)
    if m:
        inv_no = m.group(0)
    if not inv_no:
        jm = JOB_NO_RE.search(text or "")
        if jm:
            base = jm.group(0).rsplit("-", 1)[0]
            inv_nos = invoice_db.list_inv_nos_with_prefix(f"INV-{base}-")
            if inv_nos:
                inv_no = inv_nos[0]
    if not inv_no and (active_context or {}).get("active_job_no"):
        # On a job's page: the newest invoice issued from that job's quotation.
        quo_no = quotation_db.resolve_quo_no(str(active_context["active_job_no"]))
        inv_no = next((r["inv_no"] for r in invoice_db.list_all()
                       if quo_no and r.get("quo_ref") == quo_no and r.get("inv_no")), None)
    if not inv_no:
        project_quo = find_quo_no_by_project_in_text(text or "")
        if project_quo:
            inv_no = next((r["inv_no"] for r in invoice_db.list_all()
                           if r.get("quo_ref") == project_quo and r.get("inv_no")), None)
    if not inv_no:
        client = client_hint or _client_in_text_from(invoice_db.distinct_invoices(), text or "")
        if client:
            inv_no = invoice_db.find_latest_inv_no_by_client(client)

    if inv_no:
        items = invoice_db.find_items_by_inv_no(inv_no)
        if items:
            first = items[0]
            return {
                "ref_no": inv_no,
                "received_from": first.get("client_name"),
                "project_name": first.get("project_name"),
                "amount": first.get("total_amount"),
                "currency": first.get("currency") or "MOP",
            }

    # No invoice — fall back to the latest quotation.
    quote = history_look_up(text, active_context, client_hint)
    if quote:
        total = (quote["items"][0].get("total_amount") if quote.get("items") else None)
        return {
            "ref_no": quote["quo_no"],
            "received_from": quote.get("client_name"),
            "project_name": quote.get("project_name"),
            "amount": total,
            "currency": (quote["items"][0].get("currency") if quote.get("items") else "MOP") or "MOP",
        }
    return None
