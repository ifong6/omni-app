"""TinyDB-backed receipt store.

Single JSON file at data_local_storage/receipt_storage/receipts.json.

A receipt is a payment acknowledgment — ONE record per receipt (no line items).
`inv_ref` links back to the invoice being paid.

Record shape:
    {
      "id": "<uuid4>",
      "rec_no": "REC-JCP-26-02-1",
      "inv_ref": "INV-JCP-26-02-1",
      "date": "2026-07-20",
      "received_from": "BBB建築工程有限公司",
      "project_name": "美高梅-頂燈支架計算",
      "payment_for": "美高梅-頂燈支架計算",
      "amount_mop": "4500.00",
      "amount_chinese": "肆仟伍佰元整",
      "bank_name": "",
      "check_number": "",
      "currency": "MOP",
      "date_created": "<isoformat>"
    }
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from tinydb import Query, TinyDB

from storage.locked_storage import LockedJSONStorage

from shared.constants import RECEIPT_STORAGE_DIR
from storage.tinydb_history_store import history_db


_DB_PATH = RECEIPT_STORAGE_DIR / "receipts.json"

_FIELDS = (
    "rec_no",
    "inv_ref",
    "date",
    "received_from",
    "project_name",
    "payment_for",
    "amount_mop",
    "amount_chinese",
    "status",
    "bank_name",
    "check_number",
    "currency",
)


def _amount(record: Dict[str, Any]) -> float:
    try:
        return float(str(record.get("amount_mop") or 0).replace(",", ""))
    except ValueError:
        return 0.0


def _job_of(record: Dict[str, Any]) -> Optional[str]:
    """The job a receipt belongs to: invoice (inv_ref) → its quotation → job."""
    try:
        from storage.tinydb_invoice_store import invoice_db
        from storage.tinydb_quotation_store import quotation_db
        inv = invoice_db.find_items_by_inv_no(record.get("inv_ref") or "")
        quo = quotation_db.find_items_by_quo_no(inv[0].get("quo_ref") or "") if inv else []
        return quo[0].get("job_no") if quo else None
    except Exception:
        return None


def _log(record: Dict[str, Any], kind: str, detail: str = "") -> None:
    history_db.log("receipt", record.get("rec_no") or "", kind, job_no=_job_of(record),
                   project_name=record.get("project_name"), detail=detail,
                   total=_amount(record), currency=record.get("currency"))


class TinyDBReceiptStore:
    """Minimal JSON-backed receipt store (one record per receipt)."""

    def __init__(self, path=_DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = TinyDB(str(path), storage=LockedJSONStorage, indent=2, ensure_ascii=False)
        self._table = self._db.table("receipts")

    # ---- writes -----------------------------------------------------

    def insert(self, receipt: Dict[str, Any]) -> Dict[str, Any]:
        record = {"id": receipt.get("id") or str(uuid4())}
        for field in _FIELDS:
            record[field] = receipt.get(field)
        record["date_created"] = receipt.get("date_created") or datetime.now(timezone.utc).isoformat()
        record["status"] = record.get("status") or "CREATED"
        self._table.insert(record)
        _log(record, "created")
        return record

    def delete_by_rec_no(self, rec_no: str) -> int:
        Q = Query()
        record = self.find_by_rec_no(rec_no)
        removed = len(self._table.remove(Q.rec_no == rec_no))
        if record and removed:
            _log(record, "deleted")
        return removed

    def update(self, rec_no: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Change a receipt's fields (edited in the app); logs which ones changed."""
        Q = Query()
        record = self.find_by_rec_no(rec_no)
        if not record:
            return None
        changed = {k: v for k, v in patch.items() if k in _FIELDS and record.get(k) != v}
        if changed:
            self._table.update(changed, Q.rec_no == rec_no)
            record = {**record, **changed}
            _log(record, "edited", detail=", ".join(sorted(changed)))
        return record

    def set_status(self, rec_no: str, status: str) -> int:
        """CREATED (made) → ISSUED (given / sent to the client); logs it."""
        Q = Query()
        record = self.find_by_rec_no(rec_no)
        if not record:
            return 0
        self._table.update({"status": status}, Q.rec_no == rec_no)
        _log(record, "status", status)
        return 1

    # ---- reads ------------------------------------------------------

    def find_by_rec_no(self, rec_no: str) -> Optional[Dict[str, Any]]:
        Q = Query()
        rows = self._table.search(Q.rec_no == rec_no)
        return rows[0] if rows else None

    def list_rec_nos_with_prefix(self, prefix: str) -> List[str]:
        Q = Query()
        rows = self._table.search(Q.rec_no.test(lambda v: bool(v) and v.startswith(prefix)))
        seen = {r.get("rec_no") for r in rows if r.get("rec_no")}
        return sorted(seen, reverse=True)

    def list_all(self) -> List[Dict[str, Any]]:
        return sorted(self._table.all(), key=lambda r: r.get("date_created", ""), reverse=True)

    def distinct_receipts(self) -> List[Dict[str, Any]]:
        return self.list_all()

    def find_by_project(self, project_name: str) -> List[Dict[str, Any]]:
        Q = Query()
        return self._table.search(Q.project_name == project_name)


# Module-level singleton — import as `from storage.tinydb_receipt_store import receipt_db`.
receipt_db = TinyDBReceiptStore()
