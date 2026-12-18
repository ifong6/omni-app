"""Dashboard data-access functions.

Backed by the local TinyDB stores (jobs + quotations + invoices). Payment
aggregates are returned as zeros until that domain exists too.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from finance_agent.utils.constants import QuotationStatus
from storage.tinydb_job_store import job_db
from storage.tinydb_quotation_store import quotation_db
from storage.tinydb_invoice_store import invoice_db
from storage.tinydb_history_store import history_db
from api.services import ledger_service


_EMPTY_PROGRESS = {
    "quotation_count": 0,
    "quotation_status": QuotationStatus.NOT_CREATED.value,
    "invoice_count": 0,
    "receipt_count": 0,
    "invoiced_amount": 0.0,
    "paid_amount": 0.0,
    "settled": False,
    "quoted_amount": 0.0,
    "currency": None,
}


def _status_for_job(job_no: str) -> str:
    """Quotation status to show for a job. A job can have multiple quotations
    (e.g. one per scope of work); the most-recently-created one wins, since
    that's the client-facing document currently in play — an old signed
    quotation shouldn't hide a fresh, unsent draft."""
    rows = quotation_db.find_by_job_no(job_no) if job_no else []
    if not rows:
        return QuotationStatus.NOT_CREATED.value
    latest = max(rows, key=lambda r: r.get("date_created", ""))
    return latest.get("status") or QuotationStatus.CREATED.value


def _money_links() -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    """job_no -> {"invoices": item rows, "receipts": rows}, linked by NUMBER:
    quotation.job_no -> invoice.quo_ref -> receipt.inv_ref (a receipt can also be paid
    straight against a quotation). Never by project name: annual inspections and repeat
    work reuse the same name, so name matching mixed different jobs' money."""
    from storage.tinydb_receipt_store import receipt_db
    quo_job = {r["quo_no"]: r.get("job_no") for r in quotation_db.list_all() if r.get("quo_no")}
    out: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    inv_job: Dict[str, str] = {}
    for r in invoice_db.list_all():
        job_no = quo_job.get(r.get("quo_ref") or "")
        if r.get("inv_no") and job_no:
            inv_job[r["inv_no"]] = job_no
            out.setdefault(job_no, {"invoices": [], "receipts": []})["invoices"].append(r)
    for r in receipt_db.list_all():
        ref = r.get("inv_ref") or ""
        job_no = inv_job.get(ref) or quo_job.get(ref)
        if r.get("rec_no") and job_no:
            out.setdefault(job_no, {"invoices": [], "receipts": []})["receipts"].append(r)
    return out


_NO_MONEY: Dict[str, List[Dict[str, Any]]] = {"invoices": [], "receipts": []}


def _to_dashboard_row(job: Dict[str, Any], ledger: Optional[Dict[str, Any]] = None,
                      links: Optional[Dict[str, Dict[str, List[Dict[str, Any]]]]] = None) -> Dict[str, Any]:
    progress = dict(_EMPTY_PROGRESS)
    job_no = job.get("job_no") or ""
    progress["quotation_count"] = quotation_db.count_for_job(job_no)
    progress["quotation_status"] = _status_for_job(job_no)
    money = (links if links is not None else _money_links()).get(job_no, _NO_MONEY)
    inv_rows = money["invoices"]
    progress["invoice_count"] = len({r.get("inv_no") for r in inv_rows if r.get("inv_no")})
    progress["invoiced_amount"] = sum(float(r.get("amount") or 0) for r in inv_rows)
    receipts = money["receipts"]
    progress["receipt_count"] = len({r["rec_no"] for r in receipts})
    # Money received (receipts) drives the list's Paid / Settled stage.
    progress["paid_amount"] = round(sum(_receipt_card(r)["amount"] for r in receipts), 2)
    progress["settled"] = progress["invoiced_amount"] > 0 and progress["paid_amount"] >= progress["invoiced_amount"] - 0.005
    progress["quoted_amount"], progress["currency"] = _quoted_total(job_no)
    return {
        "id": job.get("id"),
        "job_no": job.get("job_no"),
        "client": job.get("client") or None,
        "project": job.get("title"),
        "job_type": job.get("job_type") or None,
        "due_date": job.get("due_date") or None,
        "date_completed": job.get("date_completed") or None,
        "status": job.get("status"),
        "date_created": job.get("date_created"),
        "progress": progress,
        # The owner's ledger columns (報價 / 應收 / 應付 / 理論毛利 / 已收 / 已付 / 已實現毛利 / 未收 / 未付).
        "ledger": ledger if ledger is not None else ledger_service.job_ledger(job.get("job_no") or ""),
    }


def _quoted_total(job_no: str) -> tuple:
    """(sum of the job's quotation totals, their currency) for the jobs list."""
    if not job_no:
        return 0.0, None
    quo_nos = {r.get("quo_no") for r in quotation_db.find_by_job_no(job_no) if r.get("quo_no")}
    total, currency = 0.0, None
    for q in quotation_db.distinct_quotations():
        if q.get("quo_no") in quo_nos:
            try:
                total += float(q.get("total_amount") or 0)
            except (TypeError, ValueError):
                pass
            currency = currency or q.get("currency")
    return total, currency


def get_dashboard_jobs() -> List[Dict[str, Any]]:
    """Return all jobs from the local store (quotation counts wired in)."""
    ledgers = ledger_service.all_ledgers()   # one pass over every store, not one per job
    links = _money_links()
    return [_to_dashboard_row(j, ledgers.get(j.get("job_no") or ""), links) for j in job_db.list_all()]


def get_dashboard_quotations() -> List[Dict[str, Any]]:
    """Return one summary row per quotation from the local store, each with
    `signed` (omni-staged.yaml -> quotation_fields.signed)."""
    from api.services.quotation_document_service import is_signed
    return [{**q, "signed": is_signed(q["quo_no"])} for q in quotation_db.distinct_quotations()]


def _quotations_for_job(job_no: str) -> List[Dict[str, Any]]:
    """Quotation summary rows for a job, shaped for the JobDetail page
    (QuotationsTab expects id/quo_no/date_issued/status/currency/total_amount/
    revision_no; the header stepper turns 'Quoted' green when non-empty).

    Matched by job_no (the reliable link written at creation time), not by
    project_name — that field is a freeform LLM-extracted work description and
    is not guaranteed to match the job's title verbatim."""
    if not job_no:
        return []
    from api.services.quotation_document_service import is_signed
    rows = []
    job_quo_nos = {r.get("quo_no") for r in quotation_db.find_by_job_no(job_no) if r.get("quo_no")}
    for q in quotation_db.distinct_quotations():
        if q.get("quo_no") not in job_quo_nos:
            continue
        try:
            revision_no = int(q.get("revision") or 0)
        except (TypeError, ValueError):
            revision_no = 0
        rows.append({
            "id": q["quo_no"],
            "quo_no": q["quo_no"],
            "date_issued": q.get("date_issued"),
            "status": q.get("status") or QuotationStatus.CREATED.value,
            "currency": q.get("currency"),
            "total_amount": q.get("total_amount"),
            "revision_no": revision_no,
            "item_count": q.get("item_count", 0),
            "signed": is_signed(q["quo_no"]),
            "items": _line_items_for_quo(q["quo_no"]),
        })
    return rows


def _line_items_for_quo(quo_no: str) -> List[Dict[str, Any]]:
    """Line items for a quotation, shaped for the expandable row in the UI
    (mirrors fill_and_render_quotation_tool._build_ui_data.project_items)."""
    items = []
    for i, rec in enumerate(quotation_db.find_items_by_quo_no(quo_no), start=1):
        quantity = rec.get("quantity") or 1
        subtotal = rec.get("sub_amount") or 0
        items.append({
            "no": i,
            "content": rec.get("project_item_description"),
            "quantity": quantity,
            "unit": rec.get("unit"),
            "unit_price": (subtotal / quantity) if quantity else subtotal,
            "discount": 0,
            "subtotal": subtotal,
        })
    return items


def _company_for_job(job: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Build the Overview 'Company' card from the job + its quotation.

    There is no separate company record: the company name lives on the job
    (``client``) and the address/phone live on the quotation (``client_address``
    / ``client_phone``). We read those off the job's first matching quotation
    (matched by job_no, not the freeform project_name).
    """
    name = job.get("client") or None
    address = phone = None

    job_no = job.get("job_no") or ""
    if job_no:
        items = quotation_db.find_by_job_no(job_no)
        if items:
            item = items[0]
            address = item.get("client_address") or None
            phone = item.get("client_phone") or None
            if not name:
                name = item.get("client_name") or None

    if not (name or address or phone):
        return None
    return {
        "name": name,
        "phone": phone,
        "address": address,
        "contact_name": None,
        "email": None,
    }


# Invoice status: CREATED (made, not sent yet) → ISSUED (sent to the client). Paid /
# partly paid is derived from the receipts recorded against the invoice (inv_ref).
INVOICE_STATUSES = ("CREATED", "ISSUED")


def _invoice_payments(inv_no: str) -> List[Dict[str, Any]]:
    from storage.tinydb_receipt_store import receipt_db
    out = []
    for r in receipt_db.list_all():
        if r.get("inv_ref") != inv_no:
            continue
        try:
            amount = float(str(r.get("amount_mop") or 0).replace(",", ""))
        except ValueError:
            amount = 0.0
        out.append({"receipt_no": r.get("rec_no"), "date": r.get("date"), "amount": amount})
    return out


def _invoice_status(stored: Optional[str], total: Optional[float], paid: float) -> str:
    if paid > 0 and total is not None and paid >= float(total) - 0.005:
        return "PAID"
    if paid > 0:
        return "PARTIALLY_PAID"
    return (stored or "CREATED").upper()


def get_dashboard_invoices() -> List[Dict[str, Any]]:
    """Every invoice, newest first, with its status and what is still owed
    (Approvals › Invoices: to send / awaiting payment)."""
    out = []
    for summary in invoice_db.distinct_invoices():
        inv_no = summary["inv_no"]
        rows = invoice_db.find_items_by_inv_no(inv_no)
        payments = _invoice_payments(inv_no)
        paid = round(sum(p["amount"] for p in payments), 2)
        total = summary.get("total_amount")
        quo = quotation_db.find_items_by_quo_no(summary.get("quo_ref") or "")
        out.append({
            "id": inv_no,
            "invoice_no": inv_no,
            "status": _invoice_status(rows[0].get("status") if rows else None, total, paid),
            "date_issued": summary.get("date_issued"),
            "date_created": summary.get("date_created"),
            "client_name": summary.get("client_name"),
            "project_name": summary.get("project_name"),
            "quo_ref": summary.get("quo_ref"),
            "job_no": quo[0].get("job_no") if quo else None,
            "item_count": summary.get("item_count"),
            "total_amount": total,
            "currency": summary.get("currency"),
            "paid_amount": paid,
            "balance": round(float(total or 0) - paid, 2),
        })
    return out


def set_invoice_status(inv_no: str, status: str) -> Dict[str, Any]:
    status = (status or "").upper()
    if status not in INVOICE_STATUSES:
        return {"error": f"Status must be one of {', '.join(INVOICE_STATUSES)}"}
    if status == "CREATED" and _invoice_payments(inv_no):
        return {"error": f"{inv_no} has payments recorded, so it was sent — it can't go back to draft."}
    if not invoice_db.set_status(inv_no, status):
        return {"error": f"Invoice {inv_no} not found"}
    return {"invoice_no": inv_no, "status": status}


RECEIPT_STATUSES = ("CREATED", "ISSUED")


def _receipt_card(r: Dict[str, Any]) -> Dict[str, Any]:
    try:
        amount = float(str(r.get("amount_mop") or 0).replace(",", ""))
    except ValueError:
        amount = 0.0
    inv = invoice_db.find_items_by_inv_no(r.get("inv_ref") or "")
    quo = quotation_db.find_items_by_quo_no(inv[0].get("quo_ref") or "") if inv else []
    return {
        "id": r.get("rec_no"),
        "receipt_no": r.get("rec_no"),
        "status": (r.get("status") or "CREATED").upper(),
        "date": r.get("date"),
        "date_created": r.get("date_created"),
        "received_from": r.get("received_from"),
        "project_name": r.get("project_name"),
        "payment_for": r.get("payment_for"),
        "inv_ref": r.get("inv_ref"),
        "job_no": quo[0].get("job_no") if quo else None,
        "amount": amount,
        "currency": r.get("currency") or "MOP",
        "bank_name": r.get("bank_name") or None,
        "check_number": r.get("check_number") or None,
    }


def get_dashboard_receipts() -> List[Dict[str, Any]]:
    """Every receipt, newest first (Approvals › Receipts)."""
    from storage.tinydb_receipt_store import receipt_db
    return [_receipt_card(r) for r in receipt_db.list_all() if r.get("rec_no")]


def set_receipt_status(rec_no: str, status: str) -> Dict[str, Any]:
    from storage.tinydb_receipt_store import receipt_db
    status = (status or "").upper()
    if status not in RECEIPT_STATUSES:
        return {"error": f"Status must be one of {', '.join(RECEIPT_STATUSES)}"}
    if not receipt_db.set_status(rec_no, status):
        return {"error": f"Receipt {rec_no} not found"}
    return {"receipt_no": rec_no, "status": status}


_RECEIPT_EDITABLE = ("received_from", "payment_for", "date", "bank_name", "check_number")


def edit_receipt(rec_no: str, fields: Dict[str, Any]) -> Dict[str, Any]:
    """Edit a receipt from its document Summary. `amount` (a number) also rewrites the
    amount in words. Returns {"receipt_no"} or {"error"}."""
    from storage.tinydb_receipt_store import receipt_db
    from finance_agent.domains.receipt.utils.amount_to_chinese import amount_to_chinese
    if not receipt_db.find_by_rec_no(rec_no):
        return {"error": f"Receipt {rec_no} not found"}
    patch = {k: str(fields[k]).strip() for k in _RECEIPT_EDITABLE if fields.get(k) is not None}
    if fields.get("amount") is not None:
        try:
            amount = float(str(fields["amount"]).replace(",", ""))
        except ValueError:
            return {"error": "Amount must be a number."}
        if amount <= 0:
            return {"error": "Amount must be more than 0."}
        patch["amount_mop"] = f"{amount:.2f}"
        currency = (receipt_db.find_by_rec_no(rec_no) or {}).get("currency") or "MOP"
        patch["amount_chinese"] = amount_to_chinese(amount, currency)
    if "received_from" in patch and not patch["received_from"]:
        return {"error": "The receipt needs who the payment was received from."}
    receipt_db.update(rec_no, patch)
    return {"receipt_no": rec_no}


def _receipts_for_job(job_no: str) -> List[Dict[str, Any]]:
    if not job_no:
        return []
    return [_receipt_card(r) for r in _money_links().get(job_no, _NO_MONEY)["receipts"]]


def _invoices_for_job(job_no: str) -> List[Dict[str, Any]]:
    """Invoice cards for a job (linked by number, see _money_links), shaped for the
    JobDetail InvoicesTab (invoice_no/status/date_issued/date_due/total_amount/currency/items/payments)."""
    if not job_no:
        return []
    by_no: Dict[str, Dict[str, Any]] = {}
    for rec in _money_links().get(job_no, _NO_MONEY)["invoices"]:
        inv_no = rec.get("inv_no")
        if not inv_no:
            continue
        card = by_no.setdefault(inv_no, {
            "id": inv_no,
            "invoice_no": inv_no,
            "status": rec.get("status") or "CREATED",
            "date_issued": rec.get("date_issued"),
            "date_due": None,
            "total_amount": rec.get("total_amount"),
            "currency": rec.get("currency"),
            "items": [],
            "payments": _invoice_payments(inv_no),
        })
        card["items"].append({
            "description": rec.get("description"),
            "quantity": rec.get("quantity"),
            "unit": rec.get("unit"),
            "unit_price": rec.get("unit_price"),
            "amount": rec.get("amount"),
        })
    for card in by_no.values():
        paid = sum(p["amount"] for p in card["payments"])
        card["status"] = _invoice_status(card["status"], card["total_amount"], paid)
    return list(by_no.values())


def get_job_detail(job_id: str) -> Optional[Dict[str, Any]]:
    """Return a single job with its quotations (invoices still stubbed)."""
    job = job_db.find_by_id(job_id)
    if not job:
        return None
    return {
        "id": job.get("id"),
        "job_no": job.get("job_no"),
        "title": job.get("title"),
        "status": job.get("status"),
        "start_date": None,
        "notes": None,
        "quote_status": job.get("quotation_status"),
        "invoice_status": None,
        "receipt_status": None,
        "created_at": job.get("date_created"),
        "updated_at": None,
        "company": _company_for_job(job),
        "quotations": _quotations_for_job(job.get("job_no") or ""),
        "invoices": _invoices_for_job(job.get("job_no") or ""),
        "receipts": _receipts_for_job(job.get("job_no") or ""),
        "history": _history_for_job(job),
        "ledger": ledger_service.job_ledger(job.get("job_no") or ""),
        "payables": ledger_service.job_payables(job.get("job_no") or ""),
    }


_MERGEABLE = {"items_added", "item_changed", "edited"}
_MERGE_WINDOW_S = 180


def _seconds(iso: str) -> float:
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _history_for_job(job: Dict[str, Any]) -> List[Dict[str, Any]]:
    """What happened to the job's quotations / invoices, newest first. One
    request often changes several items: same-kind changes to the same document
    within a few minutes are shown as one row; the status change that signing
    triggers is folded into the "signed" row. Documents made before the history
    existed get a "created" row from their creation date."""
    job_no = job.get("job_no") or ""
    events = [dict(e) for e in history_db.for_job(job_no)]   # by number: other jobs share names

    logged = {(e["doc_type"], e["doc_no"]) for e in events if e.get("kind") == "created"}
    for q in _quotations_for_job(job_no):
        if ("quotation", q["quo_no"]) not in logged:
            rows = quotation_db.find_items_by_quo_no(q["quo_no"])
            events.append({"id": f"seed-{q['quo_no']}", "doc_type": "quotation", "doc_no": q["quo_no"],
                           "kind": "created", "count": len(rows), "detail": "",
                           "at": min((r.get("date_created") or "" for r in rows), default=""),
                           "total": q.get("total_amount"), "currency": q.get("currency")})
    for inv in _invoices_for_job(job_no):
        if ("invoice", inv.get("invoice_no")) not in logged:
            events.append({"id": f"seed-{inv.get('invoice_no')}", "doc_type": "invoice", "doc_no": inv.get("invoice_no"),
                           "kind": "created", "count": len(inv.get("items") or []), "detail": "",
                           "at": inv.get("date_issued") or "", "total": inv.get("total_amount"),
                           "currency": inv.get("currency")})
    for rec in _receipts_for_job(job_no):
        if ("receipt", rec["receipt_no"]) not in logged:
            events.append({"id": f"seed-{rec['receipt_no']}", "doc_type": "receipt", "doc_no": rec["receipt_no"],
                           "kind": "created", "count": 0, "detail": "",
                           "at": rec.get("date_created") or rec.get("date") or "", "total": rec.get("amount"),
                           "currency": rec.get("currency")})
    events.sort(key=lambda e: _seconds(e.get("at") or ""))

    out: List[Dict[str, Any]] = []
    for e in events:
        prev = out[-1] if out else None
        same_doc = prev and prev["doc_type"] == e["doc_type"] and prev["doc_no"] == e["doc_no"]
        close = same_doc and _seconds(e["at"]) - _seconds(prev["at"]) <= _MERGE_WINDOW_S
        if close and e["kind"] == "status" and prev["kind"] in ("signed", "unsigned"):
            prev.update(total=e.get("total"), at=e["at"])
            continue
        if close and e["kind"] == prev["kind"] and e["kind"] in _MERGEABLE:
            details = [d for d in (prev.get("detail") or "", e.get("detail") or "") if d]
            prev.update(count=(prev.get("count") or 1) + (e.get("count") or 1),
                        detail="、".join(dict.fromkeys("、".join(details).split("、"))),
                        total=e.get("total"), at=e["at"])
            continue
        out.append({k: e.get(k) for k in ("id", "at", "doc_type", "doc_no", "kind", "detail", "count", "total", "currency")})
    return list(reversed(out))


def render_quotation_document(quo_no: str) -> Optional[Dict[str, Any]]:
    """Fill the client's quotation template with the saved quotation.

    Reuses the same render implementation the finance agent calls
    (fill_and_render_quotation_tool), so the dashboard preview and the chat
    attachment always look identical. Returns None if the quotation doesn't
    exist; jsx_code is None when no template matched (quotation still returned).
    """
    from finance_agent.domains.quotation.tools.fill_and_render_quotation_tool import (
        fill_and_render_quotation_tool,
    )

    result = fill_and_render_quotation_tool(quo_no)
    if result.get("error"):
        return None
    # The preview's bottom button follows it: Sign → 「客戶已簽回」 (ACCEPTED) → done.
    result["quotation_status"] = quotation_db.resolve_current_status(quo_no)
    return result


def delete_dashboard_job(job_id: str) -> bool:
    """Delete a job and its quotations from the local store (matched by
    job_no — see _quotations_for_job for why that's the reliable link, not
    project_name). Returns True if the job row was removed."""
    job = job_db.find_by_id(job_id)
    if not job:
        return False
    job_no = job.get("job_no") or ""
    if job_no:
        quotation_db.delete_by_job_no(job_no)
    return job_db.delete_by_id(job_id)


def delete_dashboard_quotation(quo_no: str) -> Dict[str, Any]:
    """Delete one quotation. Refused while an invoice was issued from it
    (the invoice keeps quo_ref pointing at it). Returns {"deleted": True} or
    {"error": ..., "status": 404 | 409}."""
    if not quotation_db.find_items_by_quo_no(quo_no):
        return {"error": f"Quotation {quo_no} not found", "status": 404}
    linked = sorted({
        inv.get("inv_no") or inv.get("invoice_no") or "an invoice"
        for inv in invoice_db.list_all() if (inv.get("quo_ref") or "") == quo_no
    })
    if linked:
        return {"error": f"{quo_no} can't be deleted: invoice {', '.join(linked)} was issued from it. "
                         f"Delete the invoice first.", "status": 409}
    quotation_db.delete_by_quo_no(quo_no)
    return {"deleted": True, "quo_no": quo_no}


def _year_of(iso_str: Optional[str]) -> Optional[int]:
    if not iso_str:
        return None
    try:
        return int(iso_str[:4])
    except (ValueError, TypeError):
        return None


def _in_period(iso_str: Optional[str], year: int, until: Optional[str]) -> bool:
    """In `year`, and (when `until` = "MM-DD" is given) on or before that day of it."""
    if _year_of(iso_str) != year:
        return False
    return until is None or (iso_str or "")[5:10] <= until


def _jobs_for_year(year: int, until: Optional[str] = None) -> Dict[str, int]:
    jobs = [j for j in job_db.list_all() if _in_period(j.get("date_created"), year, until)]
    active = pending = completed = 0
    for j in jobs:
        raw_status = (j.get("status") or "").upper()
        if raw_status == "COMPLETED":
            completed += 1
        elif _status_for_job(j.get("job_no") or "") == QuotationStatus.NOT_CREATED.value:
            pending += 1
        else:
            active += 1
    return {"active": active, "pending": pending, "completed": completed, "total": len(jobs)}


def _quotations_for_year(year: int, until: Optional[str] = None) -> Dict[str, int]:
    quos = [q for q in quotation_db.distinct_quotations() if _in_period(q.get("date_created"), year, until)]
    draft = sum(1 for q in quos if q.get("status") == QuotationStatus.CREATED.value)
    sent = sum(1 for q in quos if q.get("status") == QuotationStatus.ISSUED.value)
    accepted = sum(1 for q in quos if q.get("status") == QuotationStatus.ACCEPTED.value)
    # The order is: we sign -> send -> the client signs back (ACCEPTED).
    from api.services.quotation_document_service import is_signed
    open_quos = [q for q in quos if q.get("status") != QuotationStatus.ACCEPTED.value]
    signed = {q["quo_no"] for q in open_quos if is_signed(q["quo_no"])}
    to_sign = sum(1 for q in open_quos if q["quo_no"] not in signed)
    to_send = sum(1 for q in open_quos if q["quo_no"] in signed and q.get("status") == QuotationStatus.CREATED.value)
    awaiting_client = sum(1 for q in open_quos if q["quo_no"] in signed and q.get("status") == QuotationStatus.ISSUED.value)
    return {"draft": draft, "sent": sent, "accepted": accepted, "total": len(quos),
            "to_sign": to_sign, "to_send": to_send, "awaiting_client": awaiting_client}


# An unpaid invoice counts as overdue this many days after it was issued (no due
# dates are stored; same threshold as the Approvals tab's amber).
OVERDUE_AFTER_DAYS = 30


def _invoices_for_year(year: int, until: Optional[str] = None) -> Dict[str, Any]:
    """Invoices issued in the year: still unpaid (pending), unpaid past
    OVERDUE_AFTER_DAYS (overdue), fully paid (receipts), and the amount invoiced."""
    invs = [
        i for i in invoice_db.distinct_invoices()
        if _in_period(i.get("date_issued") or i.get("date_created"), year, until)
    ]
    today = date.today()
    pending = overdue = paid_count = 0
    for i in invs:
        total = float(i.get("total_amount") or 0)
        paid = sum(p["amount"] for p in _invoice_payments(i["inv_no"]))
        if total > 0 and paid >= total - 0.005:
            paid_count += 1
            continue
        if (i.get("status") or "").upper() == "CREATED":
            continue   # a draft isn't owed yet
        pending += 1
        issued = (i.get("date_issued") or i.get("date_created") or "")[:10]
        try:
            if (today - date.fromisoformat(issued)).days > OVERDUE_AFTER_DAYS:
                overdue += 1
        except ValueError:
            pass
    revenue = sum(float(i.get("total_amount") or 0) for i in invs)
    return {"pending": pending, "paid": paid_count, "overdue": overdue, "total": len(invs), "revenue": revenue}


def _received_for_year(year: int, until: Optional[str] = None) -> float:
    """收入 / revenue: money actually received (receipts), by receipt date."""
    from storage.tinydb_receipt_store import receipt_db
    total = 0.0
    for r in receipt_db.list_all():
        if _in_period(r.get("date"), year, until):
            try:
                total += float(str(r.get("amount_mop") or 0).replace(",", ""))
            except ValueError:
                pass
    return round(total, 2)


def _trend(curr: float, prev: float) -> Dict[str, Any]:
    """Change vs the comparison period; `previous` is that period's value."""
    if prev == 0:
        base = {"value": 0, "is_up": True} if curr == 0 else {"value": 100, "is_up": True}
    else:
        pct = round((curr - prev) / prev * 100)
        base = {"value": abs(pct), "is_up": pct >= 0}
    return {**base, "previous": prev}


def get_home_summary(year: int) -> Dict[str, Any]:
    """Aggregate counts/totals for the Home page summary cards, scoped to a
    calendar year (by date_created / date_issued), each with a trend against
    the previous year. For the current year the comparison is like-for-like:
    last year up to the same day ("2025 same period"), not all of last year.
    Revenue (收入) is the money received in the year (receipts), not the amount invoiced."""
    today = date.today()
    until = today.strftime("%m-%d") if year == today.year else None
    jobs_this, jobs_prev = _jobs_for_year(year), _jobs_for_year(year - 1, until)
    quos_this, quos_prev = _quotations_for_year(year), _quotations_for_year(year - 1, until)
    inv_this, inv_prev = _invoices_for_year(year), _invoices_for_year(year - 1, until)
    rev_this, rev_prev = _received_for_year(year), _received_for_year(year - 1, until)

    return {
        "year": year,
        # What every trend is measured against.
        "compare": {"year": year - 1, "same_period": until is not None,
                    "until": f"{year - 1}-{until}" if until else f"{year - 1}-12-31"},
        "jobs": {**jobs_this, "trend": _trend(jobs_this["total"], jobs_prev["total"])},
        "quotations": {**quos_this, "trend": _trend(quos_this["total"], quos_prev["total"])},
        "invoices": {**inv_this, "trend": _trend(inv_this["total"], inv_prev["total"])},
        "revenue": {
            "total": rev_this,
            "currency": "MOP",
            "trend": _trend(rev_this, rev_prev),
        },
    }
