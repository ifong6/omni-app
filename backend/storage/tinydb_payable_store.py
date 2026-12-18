"""TinyDB-backed vendor payables: what the firm owes / paid OTHER companies for a job.

A consultancy often hires a vendor to deliver part of a client's job (e.g. the
registered lift-inspection company, the annual fire-services inspector). That
cost is the job's 應付 (payable); paying it is 已付 (paid). With the client side
(應收 = invoiced, 已收 = received) it gives the job's ledger:

    理論毛利潤 (theoretical gross profit) = 應收 − 應付
    已實現毛利潤 (realised gross profit)   = 已收 − 已付
    未付 (still to pay vendors)            = 應付 − 已付

Single JSON file at data_local_storage/payable_storage/payables.json, two tables:

  payables (one record per vendor bill):
    {
      "id": "<uuid4>",
      "pay_no": "AP-JICP-26-03-1",       # AP-{job base}-{n}
      "job_no": "JICP-26-03-1",
      "quo_no": "Q-JICP-26-03-1",        # optional
      "quo_item": "升降機類設備",          # the quotation item the vendor performs (optional)
      "vendor_name": "大昌升降機工程有限公司",
      "description": "升降機年度檢測（2部）",
      "amount": 3600.0,
      "currency": "MOP",
      "date": "2026-10-10",              # vendor bill date
      "due_date": "2026-11-09" | None,
      "date_created": "<isoformat>"
    }

  vendor_payments (one record per payment to a vendor):
    {
      "id": "<uuid4>",
      "pay_ref": "AP-JICP-26-03-1",      # the bill it pays
      "job_no": "JICP-26-03-1",
      "vendor_name": "大昌升降機工程有限公司",
      "amount": 3600.0,
      "date": "2026-10-21",
      "method": "cheque" | "transfer" | "interbank" | "cash",
      "bank_name": "中國銀行澳門分行",
      "check_number": "512233",
      "currency": "MOP",
      "date_created": "<isoformat>"
    }

A bill's status is derived (OPEN / PARTIALLY_PAID / PAID) from its payments —
never stored — the same way invoices are derived from receipts.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from tinydb import Query, TinyDB

from storage.locked_storage import LockedJSONStorage
from shared.constants import PAYABLE_STORAGE_DIR
from storage.tinydb_history_store import history_db

_DB_PATH = PAYABLE_STORAGE_DIR / "payables.json"

_BILL_FIELDS = ("pay_no", "job_no", "quo_no", "quo_item", "vendor_name", "description", "amount", "currency",
                "date", "due_date")
_PAYMENT_FIELDS = ("pay_ref", "job_no", "vendor_name", "amount", "date", "method", "bank_name", "check_number",
                   "currency")


def _f(value: Any) -> float:
    try:
        return float(str(value or 0).replace(",", ""))
    except ValueError:
        return 0.0


class TinyDBPayableStore:
    """Vendor bills and the payments made on them."""

    def __init__(self, path=_DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = TinyDB(str(path), storage=LockedJSONStorage, indent=2, ensure_ascii=False)
        self._bills = self._db.table("payables")
        self._payments = self._db.table("vendor_payments")

    # ---- writes -----------------------------------------------------

    def next_pay_no(self, job_no: str) -> str:
        base = job_no.rsplit("-", 1)[0]
        n = sum(1 for b in self._bills.all() if str(b.get("pay_no") or "").startswith(f"AP-{base}-"))
        return f"AP-{base}-{n + 1}"

    def add_bill(self, bill: Dict[str, Any]) -> Dict[str, Any]:
        record = {"id": bill.get("id") or str(uuid4())}
        for field in _BILL_FIELDS:
            record[field] = bill.get(field)
        record["pay_no"] = record["pay_no"] or self.next_pay_no(record["job_no"] or "")
        record["amount"] = _f(record["amount"])
        record["currency"] = record["currency"] or "MOP"
        record["date_created"] = bill.get("date_created") or datetime.now(timezone.utc).isoformat()
        self._bills.insert(record)
        history_db.log("payable", record["pay_no"], "created", job_no=record["job_no"], detail=record["vendor_name"] or "",
                       total=record["amount"], currency=record["currency"])
        return record

    def add_payment(self, payment: Dict[str, Any]) -> Dict[str, Any]:
        record = {"id": payment.get("id") or str(uuid4())}
        for field in _PAYMENT_FIELDS:
            record[field] = payment.get(field)
        record["amount"] = _f(record["amount"])
        record["currency"] = record["currency"] or "MOP"
        record["date_created"] = payment.get("date_created") or datetime.now(timezone.utc).isoformat()
        self._payments.insert(record)
        history_db.log("payable", record["pay_ref"] or "", "paid", job_no=record["job_no"],
                       detail=record["vendor_name"] or "", total=record["amount"], currency=record["currency"])
        return record

    def set_due_date(self, pay_no: str, due_date: str) -> int:
        """Change when a bill must be paid. Returns the number of bills updated."""
        return len(self._bills.update({"due_date": due_date}, Query().pay_no == pay_no))

    # ---- reads ------------------------------------------------------

    def bills(self, job_no: Optional[str] = None) -> List[Dict[str, Any]]:
        if job_no is None:
            return self._bills.all()
        return self._bills.search(Query().job_no == job_no)

    def payments(self, job_no: Optional[str] = None) -> List[Dict[str, Any]]:
        if job_no is None:
            return self._payments.all()
        return self._payments.search(Query().job_no == job_no)

    def bill_status(self, bill: Dict[str, Any], payments: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """{paid, balance, status} for one bill, from its payments."""
        pays = payments if payments is not None else self._payments.search(Query().pay_ref == bill.get("pay_no"))
        paid = round(sum(_f(p.get("amount")) for p in pays if p.get("pay_ref") == bill.get("pay_no")), 2)
        amount = _f(bill.get("amount"))
        status = "PAID" if paid >= amount - 0.005 and amount > 0 else "PARTIALLY_PAID" if paid > 0 else "OPEN"
        return {"paid": paid, "balance": round(amount - paid, 2), "status": status}


payable_db = TinyDBPayableStore()
