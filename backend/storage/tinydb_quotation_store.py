"""TinyDB-backed quotation store.

Single JSON file at data_local_storage/quotation_storage/quotations.json.

One record PER ITEM (mirrors the previous Supabase row-per-item model), so a
quotation with N line items is N records sharing the same quo_no / total_amount.
This keeps find_items_by_quo_no() and fill_and_render_quotation_tool() shapes
unchanged. Client details are inlined (no company FK).

Item record shape:
    {
      "id": "<uuid4>",
      "quo_no": "Q-JCP-26-02-1",
      "job_no": "JCP-26-02-1",
      "status": "CREATED",
      "date_issued": "2026-07-13" | None,
      "client_name": "BBB建築工程有限公司",
      "client_address": "",
      "client_phone": "",
      "project_name": "美高梅-頂燈支架計算",
      "project_item_description": "支撐架計算",
      "sub_amount": 4500.0,
      "total_amount": 4500.0,
      "currency": "MOP",
      "revision": "00",
      "quantity": 1.0,
      "unit": "Lot",
      "date_created": "<isoformat>"
    }

``job_no`` is the reliable link back to the owning job (``project_name`` is a
freeform LLM-extracted work description and is NOT guaranteed to match the
job's title verbatim — never match jobs<->quotations on it).
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from tinydb import Query, TinyDB

from storage.locked_storage import LockedJSONStorage

from shared.constants import QUOTATION_STORAGE_DIR
from storage.tinydb_history_store import history_db


_DB_PATH = QUOTATION_STORAGE_DIR / "quotations.json"

_CLIENT_FIELDS = {"client_name", "client_address", "client_phone"}


def _heading(row: Dict[str, Any]) -> str:
    return (str(row.get("project_item_description") or "").splitlines() or [""])[0].strip()


def _total(rows: List[Dict[str, Any]]) -> float:
    return sum(float(r.get("sub_amount") or 0) for r in rows)


def _backfill_created(quo_no: str, rows: List[Dict[str, Any]]) -> None:
    """A quotation saved before the history existed: record its "created" (at
    its real creation time) before the first change is logged."""
    if rows and not history_db.has_created("quotation", quo_no):
        history_db.log("quotation", quo_no, "created", job_no=rows[0].get("job_no"), count=len(rows),
                       total=_total(rows), currency=rows[0].get("currency"),
                       at=min((r.get("date_created") or "" for r in rows), default="") or None)


_ITEM_FIELDS = (
    "quo_no",
    "job_no",
    "status",
    "date_issued",
    "client_name",
    "client_address",
    "client_phone",
    "project_name",
    "project_item_description",
    "sub_amount",
    "total_amount",
    "currency",
    "revision",
    "quantity",
    "unit",
)


class TinyDBQuotationStore:
    """Minimal JSON-backed quotation store (one record per line item)."""

    def __init__(self, path=_DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = TinyDB(str(path), storage=LockedJSONStorage, indent=2, ensure_ascii=False)
        self._table = self._db.table("quotations")

    # ---- writes -----------------------------------------------------

    def insert_items(self, items: List[Dict[str, Any]], _log: bool = True) -> List[Dict[str, Any]]:
        """Insert one record per item. Returns the stored records (with ids).
        Logs "created" (new quotation) or "items_added" to the job history."""
        existed = {}
        for q in {i.get("quo_no") for i in items if i.get("quo_no")}:
            rows = self.find_items_by_quo_no(q)
            existed[q] = bool(rows)
            if _log:
                _backfill_created(q, rows)
        inserted = []
        for item in items:
            record = {"id": item.get("id") or str(uuid4())}
            for field in _ITEM_FIELDS:
                record[field] = item.get(field)
            record["date_created"] = item.get("date_created") or datetime.now(timezone.utc).isoformat()
            self._table.insert(record)
            inserted.append(record)
        if _log:
            for quo_no, had in existed.items():
                new = [r for r in inserted if r.get("quo_no") == quo_no]
                rows = self.find_items_by_quo_no(quo_no)
                history_db.log(
                    "quotation", quo_no, "items_added" if had else "created",
                    job_no=new[0].get("job_no"), count=len(new),
                    detail="、".join(h for h in (_heading(r) for r in new) if h),
                    total=_total(rows), currency=new[0].get("currency"))
        return inserted

    def update_items(
        self,
        quo_no: str,
        patch: Dict[str, Any],
        item_id: Optional[str] = None,
        item_description: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Update items of a quotation. Optionally target a single item by id or
        description; otherwise every item of the quo_no is updated."""
        clean = {k: v for k, v in patch.items() if v is not None}
        if not clean:
            return self.find_items_by_quo_no(quo_no)

        Q = Query()
        if item_id:
            cond = (Q.quo_no == quo_no) & (Q.id == item_id)
        elif item_description:
            cond = (Q.quo_no == quo_no) & (Q.project_item_description == item_description)
        else:
            cond = Q.quo_no == quo_no

        before = self.find_items_by_quo_no(quo_no)
        _backfill_created(quo_no, before)
        self._table.update(clean, cond)
        rows = self.find_items_by_quo_no(quo_no)
        self._log_update(quo_no, clean, before, rows, item_id, item_description)
        return rows

    def _log_update(self, quo_no, clean, before, rows, item_id, item_description) -> None:
        targets = [r for r in before
                   if (not item_id and not item_description)
                   or (item_id and r.get("id") == item_id)
                   or (item_description and r.get("project_item_description") == item_description)]
        # Only values that really changed; the total is re-synced after every change.
        keys = {k for k in clean if k != "total_amount" and any(r.get(k) != clean[k] for r in targets)}
        if not keys or not rows:
            return
        base = rows[0]
        common = dict(job_no=base.get("job_no"), total=_total(rows), currency=base.get("currency"))
        if "status" in keys:
            history_db.log("quotation", quo_no, "status", detail=str(clean["status"]), **common)
        elif keys <= _CLIENT_FIELDS:
            history_db.log("quotation", quo_no, "client_changed", detail=", ".join(sorted(keys)), **common)
        else:
            idx = next((i for i, r in enumerate(before)
                        if (item_id and r.get("id") == item_id)
                        or (item_description and r.get("project_item_description") == item_description)), None)
            detail = (f"{idx + 1}. {_heading(rows[idx])}" if idx is not None and idx < len(rows) else "")
            history_db.log("quotation", quo_no, "item_changed", detail=detail, **common)

    # ---- reads ------------------------------------------------------

    def find_items_by_quo_no(self, quo_no: str) -> List[Dict[str, Any]]:
        Q = Query()
        return self._table.search(Q.quo_no == quo_no)

    def list_quo_nos_with_prefix(self, prefix: str) -> List[str]:
        """Distinct quo_no values starting with `prefix`, newest-sequence first."""
        Q = Query()
        rows = self._table.search(Q.quo_no.test(lambda v: bool(v) and v.startswith(prefix)))
        seen = {r.get("quo_no") for r in rows if r.get("quo_no")}
        return sorted(seen, reverse=True)

    def list_all(self) -> List[Dict[str, Any]]:
        return sorted(self._table.all(), key=lambda r: r.get("date_created", ""), reverse=True)

    def find_latest_quo_no_by_client(self, client_name: str) -> Optional[str]:
        """Newest quotation number for a client (list_all is newest-first).

        Matches on a whitespace-insensitive, case-insensitive client_name so
        "issue an invoice for BBB建築工程有限公司" resolves to that client's most
        recent quotation. Returns None if the client has no quotation.
        """
        needle = "".join((client_name or "").split()).lower()
        if not needle:
            return None
        for row in self.list_all():
            name = "".join((row.get("client_name") or "").split()).lower()
            if name and name == needle and row.get("quo_no"):
                return row["quo_no"]
        return None

    def distinct_quotations(self) -> List[Dict[str, Any]]:
        """One summary row per quo_no (first item's shared fields + item count)."""
        by_no: Dict[str, Dict[str, Any]] = {}
        for row in self.list_all():
            quo_no = row.get("quo_no")
            if not quo_no:
                continue
            summary = by_no.setdefault(quo_no, {
                "quo_no": quo_no,
                "status": row.get("status"),
                "date_issued": row.get("date_issued"),
                "client_name": row.get("client_name"),
                "project_name": row.get("project_name"),
                "total_amount": row.get("total_amount"),
                "currency": row.get("currency"),
                "revision": row.get("revision"),
                "item_count": 0,
                "date_created": row.get("date_created"),
            })
            summary["item_count"] += 1
        return sorted(by_no.values(), key=lambda r: r.get("date_created", ""), reverse=True)

    def find_by_job_no(self, job_no: str) -> List[Dict[str, Any]]:
        Q = Query()
        return self._table.search(Q.job_no == job_no)

    def delete_by_job_no(self, job_no: str) -> int:
        """Remove every item row linked to a job. Returns the count removed."""
        Q = Query()
        for quo_no in {r.get("quo_no") for r in self.find_by_job_no(job_no) if r.get("quo_no")}:
            _backfill_created(quo_no, self.find_items_by_quo_no(quo_no))
            history_db.log("quotation", quo_no, "deleted", job_no=job_no)
        return len(self._table.remove(Q.job_no == job_no))

    def delete_by_quo_no(self, quo_no: str) -> int:
        """Remove a quotation: every item row of the quo_no and its document
        overrides (edits / signatures). Returns the item rows removed."""
        Q = Query()
        rows = self.find_items_by_quo_no(quo_no)
        _backfill_created(quo_no, rows)
        removed = len(self._table.remove(Q.quo_no == quo_no))
        self._db.table("document_overrides").remove(Q.quo_no == quo_no)
        if rows:
            history_db.log("quotation", quo_no, "deleted", job_no=rows[0].get("job_no"),
                           total=_total(rows), currency=rows[0].get("currency"))
        return removed

    def count_for_job(self, job_no: str) -> int:
        """Number of distinct quotations linked to a job."""
        return len({r.get("quo_no") for r in self.find_by_job_no(job_no) if r.get("quo_no")})

    def resolve_quo_no(self, identifier: str) -> Optional[str]:
        """Resolve an identifier to an existing quotation number.

        Accepts either a real quo_no (e.g. 'Q-JCP-26-02-1'), returned as-is if it
        exists, or a job number (e.g. 'JCP-26-02-1'), mapped to the latest quotation
        for that job. Users naturally reference the job number when asking to update
        "the quotation", so this bridges the gap. Returns None if nothing matches.
        """
        if not identifier:
            return None
        identifier = identifier.strip()
        if self.find_items_by_quo_no(identifier):
            return identifier
        # Treat as a job number. Quotations are numbered "Q-{job_no}", so try that
        # first, then any quotation linked to the job (newest first). Never match
        # by month prefix — that picks up a different job's quotation.
        if self.find_items_by_quo_no(f"Q-{identifier}"):
            return f"Q-{identifier}"
        rows = sorted(self.find_by_job_no(identifier), key=lambda r: r.get("date_created", ""), reverse=True)
        return next((r["quo_no"] for r in rows if r.get("quo_no")), None)

    def replace_items(self, quo_no: str, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Replace a quotation's line items, keeping its shared fields (job,
        status, client, revision, ...) from the current first row. Row i keeps
        the id / date_created of the old row i so links and ordering survive."""
        old = self.find_items_by_quo_no(quo_no)
        if not old:
            return []
        base = {k: old[0].get(k) for k in _ITEM_FIELDS}
        records = []
        for i, item in enumerate(items):
            prev = old[i] if i < len(old) else {}
            records.append({
                **base, **item, "quo_no": quo_no,
                "id": prev.get("id") or str(uuid4()),
                "date_created": prev.get("date_created") or datetime.now(timezone.utc).isoformat(),
            })
        Q = Query()
        _backfill_created(quo_no, old)
        self._table.remove(Q.quo_no == quo_no)
        stored = self.insert_items(records, _log=False)
        key = lambda r: (r.get("project_item_description"), float(r.get("quantity") or 0),
                         r.get("unit") or "", float(r.get("sub_amount") or 0))
        if [key(r) for r in old] != [key(r) for r in stored]:
            history_db.log("quotation", quo_no, "edited", job_no=base.get("job_no"), count=len(stored),
                           detail="items", total=_total(stored), currency=base.get("currency"))
        return stored

    # ---- document overrides ----------------------------------------
    # Template props the user edited or signed on a quotation's document
    # (remarks, company details, signature_map, signature dates) — values that
    # are not part of the item rows. Merged over the template's defaults when
    # the quotation is rendered.

    def get_overrides(self, quo_no: str) -> Dict[str, Any]:
        Q = Query()
        row = self._db.table("document_overrides").get(Q.quo_no == quo_no)
        return dict(row.get("props") or {}) if row else {}

    def set_overrides(self, quo_no: str, props: Dict[str, Any]) -> Dict[str, Any]:
        Q = Query()
        old = self.get_overrides(quo_no)
        _backfill_created(quo_no, self.find_items_by_quo_no(quo_no))
        self._db.table("document_overrides").upsert({"quo_no": quo_no, "props": props}, Q.quo_no == quo_no)
        rows = self.find_items_by_quo_no(quo_no)
        base = rows[0] if rows else {}
        common = dict(job_no=base.get("job_no"), total=_total(rows) if rows else None, currency=base.get("currency"))
        old_sig, new_sig = old.get("signature_map") or {}, props.get("signature_map") or {}
        if new_sig != old_sig:
            history_db.log("quotation", quo_no, "signed" if len(new_sig) >= len(old_sig) and new_sig else "unsigned",
                           **common)
        else:
            # Document fields the user edited (not signature dates / status bookkeeping).
            skip = lambda k: k == "signature_map" or k.endswith("_date") or k == "status_before_signed"
            changed = sorted(k for k in set(props) | set(old) if not skip(k) and props.get(k) != old.get(k))
            if changed:
                history_db.log("quotation", quo_no, "edited", detail="document", **common)
        return props

    def resolve_current_status(self, quo_no: str) -> str:
        """Current status of a quotation (its first item row), defaulting to
        'CREATED' for rows saved before the status field existed."""
        rows = self.find_items_by_quo_no(quo_no)
        return (rows[0].get("status") if rows else None) or "CREATED"


# Module-level singleton — import as `from storage.tinydb_quotation_store import quotation_db`.
quotation_db = TinyDBQuotationStore()
