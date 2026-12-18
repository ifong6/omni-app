"""A job's money ledger — the owner's spreadsheet columns, computed in one place.

    報價金額  quoted          sum of the job's quotation totals
    未出INV金額 not_invoiced   quoted − receivable (never below 0)
    應收      receivable      invoiced to the client
    應付      payable         vendor bills for the job (storage/tinydb_payable_store.py)
    理論毛利潤 gross_profit    receivable − payable
    已收      received        receipts against the job's invoices
    已付      paid_out        payments made to vendors for the job
    已實現毛利潤 realized_profit received − paid_out
    未收      unreceived      receivable − received
    未付      unpaid          payable − paid_out

Invoices link to a job through their quotation (quo_ref → job_no), receipts
through their invoice (inv_ref), vendor bills / payments directly by job_no.
`all_ledgers()` reads every store once, so the 400-job list stays fast.
"""

from typing import Any, Dict, Optional

from storage.tinydb_invoice_store import invoice_db
from storage.tinydb_payable_store import payable_db
from storage.tinydb_quotation_store import quotation_db
from storage.tinydb_receipt_store import receipt_db

FIELDS = ("quoted", "not_invoiced", "receivable", "payable", "gross_profit", "received", "paid_out",
          "realized_profit", "unreceived", "unpaid")


def _f(value: Any) -> float:
    try:
        return float(str(value or 0).replace(",", ""))
    except ValueError:
        return 0.0


def _empty() -> Dict[str, float]:
    return {k: 0.0 for k in FIELDS}


def all_ledgers() -> Dict[str, Dict[str, Any]]:
    """job_no -> ledger, for every job that has any money record."""
    out: Dict[str, Dict[str, Any]] = {}

    def led(job_no: Optional[str]) -> Optional[Dict[str, Any]]:
        if not job_no:
            return None
        return out.setdefault(job_no, {**_empty(), "currency": "MOP"})

    quo_job: Dict[str, str] = {}
    seen_quo = set()
    for r in quotation_db.list_all():
        q, j = r.get("quo_no"), r.get("job_no")
        if not q:
            continue
        quo_job[q] = j
        if q not in seen_quo and led(j) is not None:
            seen_quo.add(q)
            out[j]["quoted"] += _f(r.get("total_amount"))
            out[j]["currency"] = r.get("currency") or "MOP"

    inv_job: Dict[str, str] = {}
    seen_inv = set()
    for r in invoice_db.list_all():
        n = r.get("inv_no")
        j = quo_job.get(r.get("quo_ref") or "")
        if not n:
            continue
        inv_job[n] = j
        if n not in seen_inv and led(j) is not None:
            seen_inv.add(n)
            out[j]["receivable"] += _f(r.get("total_amount"))

    for r in receipt_db.list_all():
        j = inv_job.get(r.get("inv_ref") or "")
        if led(j) is not None:
            out[j]["received"] += _f(r.get("amount_mop"))

    for b in payable_db.bills():
        if led(b.get("job_no")) is not None:
            out[b["job_no"]]["payable"] += _f(b.get("amount"))
    for p in payable_db.payments():
        if led(p.get("job_no")) is not None:
            out[p["job_no"]]["paid_out"] += _f(p.get("amount"))

    for ledger in out.values():
        ledger["not_invoiced"] = max(0.0, ledger["quoted"] - ledger["receivable"])
        ledger["gross_profit"] = ledger["receivable"] - ledger["payable"]
        ledger["realized_profit"] = ledger["received"] - ledger["paid_out"]
        ledger["unreceived"] = ledger["receivable"] - ledger["received"]
        ledger["unpaid"] = ledger["payable"] - ledger["paid_out"]
        for k in FIELDS:
            ledger[k] = round(ledger[k], 2)
    return out


def job_ledger(job_no: str) -> Dict[str, Any]:
    """One job's ledger (all zeros when it has no money records yet)."""
    return all_ledgers().get(job_no) or {**_empty(), "currency": "MOP"}


def _due(bill: Dict[str, Any]) -> Optional[str]:
    """The bill's deadline: its own, else payment_terms.default_days after the bill date (older bills)."""
    if bill.get("due_date"):
        return bill["due_date"]
    if not bill.get("date"):
        return None
    from datetime import date
    from finance_agent.services import payment_terms
    try:
        return payment_terms.due_date(date.fromisoformat(str(bill["date"])[:10]))[0].isoformat()
    except ValueError:
        return None


def job_payables(job_no: str) -> list:
    """The job's vendor bills with their payments and derived status (job page)."""
    payments = payable_db.payments(job_no)
    out = []
    for b in sorted(payable_db.bills(job_no), key=lambda b: b.get("date") or ""):
        st = payable_db.bill_status(b, payments)
        out.append({
            "pay_no": b.get("pay_no"), "vendor_name": b.get("vendor_name"), "description": b.get("description"),
            "quo_item": b.get("quo_item"), "amount": _f(b.get("amount")), "currency": b.get("currency") or "MOP",
            "date": b.get("date"), "due_date": _due(b), **st,
            "payments": [{"date": p.get("date"), "amount": _f(p.get("amount")), "method": p.get("method"),
                          "check_number": p.get("check_number"), "bank_name": p.get("bank_name")}
                         for p in payments if p.get("pay_ref") == b.get("pay_no")],
        })
    return out
