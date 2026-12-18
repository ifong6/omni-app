"""TinyDB-backed invoice store.

Single JSON file at data_local_storage/invoice_storage/invoices.json.

One record PER LINE ITEM (mirrors the quotation store's row-per-item model), so
an invoice with N line items is N records sharing the same inv_no / total_amount.
Client details are inlined (no company FK); quo_ref links back to the source
quotation.

Item record shape:
    {
      "id": "<uuid4>",
      "inv_no": "INV-JCP-26-02-1",
      "quo_ref": "Q-JCP-26-02-1",
      "date_issued": "2026-07-19" | None,
      "client_name": "BBB建築工程有限公司",
      "client_address": "",
      "client_phone": "",
      "project_name": "美高梅-頂燈支架計算",
      "description": "美高梅-頂燈支架計算",
      "quantity": 1.0,
      "unit": "Lot",
      "unit_price": 4500.0,
      "discount": 0,
      "amount": 4500.0,
      "total_amount": 4500.0,
      "currency": "MOP",
      "date_created": "<isoformat>"
    }
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from tinydb import Query, TinyDB

from storage.locked_storage import LockedJSONStorage

from shared.constants import INVOICE_STORAGE_DIR
from storage.tinydb_history_store import history_db


_DB_PATH = INVOICE_STORAGE_DIR / "invoices.json"

_ITEM_FIELDS = (
    "inv_no",
    "quo_ref",
    "date_issued",
    "due_date",          # when the client must pay (payment_terms: the user's deadline, else the default)
    "client_name",
    "client_address",
    "client_phone",
    "project_name",
    "description",
    "quantity",
    "unit",
    "unit_price",
    "discount",
    "amount",
    "total_amount",
    "currency",
)


def _job_of(row: Dict[str, Any]) -> Optional[str]:
    """The job an invoice belongs to, via its source quotation."""
    try:
        from storage.tinydb_quotation_store import quotation_db
        quo = quotation_db.find_items_by_quo_no(row.get("quo_ref") or "")
        return quo[0].get("job_no") if quo else None
    except Exception:
        return None


class TinyDBInvoiceStore:
    """Minimal JSON-backed invoice store (one record per line item)."""

    def __init__(self, path=_DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = TinyDB(str(path), storage=LockedJSONStorage, indent=2, ensure_ascii=False)
        self._table = self._db.table("invoices")

    # ---- writes -----------------------------------------------------

    def insert_items(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Insert one record per item. Returns the stored records (with ids).
        Logs "created" for a new invoice to the job history."""
        new_nos = {i.get("inv_no") for i in items if i.get("inv_no") and not self.find_items_by_inv_no(i.get("inv_no"))}
        inserted = []
        for item in items:
            record = {"id": item.get("id") or str(uuid4())}
            for field in _ITEM_FIELDS:
                record[field] = item.get(field)
            record["date_created"] = item.get("date_created") or datetime.now(timezone.utc).isoformat()
            self._table.insert(record)
            inserted.append(record)
        for inv_no in new_nos:
            rows = [r for r in inserted if r.get("inv_no") == inv_no]
            history_db.log("invoice", inv_no, "created", job_no=_job_of(rows[0]),
                           project_name=rows[0].get("project_name"), count=len(rows),
                           total=float(rows[0].get("total_amount") or sum(float(r.get("amount") or 0) for r in rows)),
                           currency=rows[0].get("currency"))
        return inserted

    def delete_by_inv_no(self, inv_no: str) -> int:
        Q = Query()
        rows = self.find_items_by_inv_no(inv_no)
        removed = self._table.remove(Q.inv_no == inv_no)
        if rows:
            history_db.log("invoice", inv_no, "deleted", job_no=_job_of(rows[0]),
                           project_name=rows[0].get("project_name"),
                           total=float(rows[0].get("total_amount") or 0), currency=rows[0].get("currency"))
        return len(removed)

    def set_status(self, inv_no: str, status: str) -> int:
        """Set the invoice's status on all its rows (CREATED → ISSUED …); logs it."""
        Q = Query()
        rows = self.find_items_by_inv_no(inv_no)
        if not rows:
            return 0
        self._table.update({"status": status}, Q.inv_no == inv_no)
        history_db.log("invoice", inv_no, "status", job_no=_job_of(rows[0]),
                       project_name=rows[0].get("project_name"), detail=status,
                       total=float(rows[0].get("total_amount") or 0), currency=rows[0].get("currency"))
        return len(rows)

    def set_due_date(self, inv_no: str, due_date: str) -> int:
        """Change when the client must pay this invoice (all its rows). Returns the rows updated."""
        return len(self._table.update({"due_date": due_date}, Query().inv_no == inv_no))

    # ---- reads ------------------------------------------------------

    def find_items_by_inv_no(self, inv_no: str) -> List[Dict[str, Any]]:
        Q = Query()
        return self._table.search(Q.inv_no == inv_no)

    def list_inv_nos_with_prefix(self, prefix: str) -> List[str]:
        """Distinct inv_no values starting with `prefix`, newest-sequence first."""
        Q = Query()
        rows = self._table.search(Q.inv_no.test(lambda v: bool(v) and v.startswith(prefix)))
        seen = {r.get("inv_no") for r in rows if r.get("inv_no")}
        return sorted(seen, reverse=True)

    def list_all(self) -> List[Dict[str, Any]]:
        return sorted(self._table.all(), key=lambda r: r.get("date_created", ""), reverse=True)

    def find_latest_inv_no_by_client(self, client_name: str) -> Optional[str]:
        """Newest invoice number for a client (list_all is newest-first);
        whitespace/case-insensitive match. Returns None if the client has none."""
        needle = "".join((client_name or "").split()).lower()
        if not needle:
            return None
        for row in self.list_all():
            name = "".join((row.get("client_name") or "").split()).lower()
            if name and name == needle and row.get("inv_no"):
                return row["inv_no"]
        return None

    def distinct_invoices(self) -> List[Dict[str, Any]]:
        """One summary row per inv_no (first item's shared fields + item count)."""
        by_no: Dict[str, Dict[str, Any]] = {}
        for row in self.list_all():
            inv_no = row.get("inv_no")
            if not inv_no:
                continue
            summary = by_no.setdefault(inv_no, {
                "inv_no": inv_no,
                "quo_ref": row.get("quo_ref"),
                "date_issued": row.get("date_issued"),
                "client_name": row.get("client_name"),
                "project_name": row.get("project_name"),
                "total_amount": row.get("total_amount"),
                "currency": row.get("currency"),
                "item_count": 0,
                "date_created": row.get("date_created"),
            })
            summary["item_count"] += 1
        return sorted(by_no.values(), key=lambda r: r.get("date_created", ""), reverse=True)

    def find_by_project(self, project_name: str) -> List[Dict[str, Any]]:
        """All item records for a project title (dashboard job detail)."""
        Q = Query()
        return self._table.search(Q.project_name == project_name)


# Module-level singleton — import as `from storage.tinydb_invoice_store import invoice_db`.
invoice_db = TinyDBInvoiceStore()
