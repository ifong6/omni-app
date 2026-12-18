"""TinyDB-backed document history (what happened to a job's quotations / invoices).

Single JSON file at data_local_storage/history_storage/history.json. One record
per change, written by the quotation / invoice stores themselves, so every path
(agent tools, the app's Edit / Mark as Sent / Sign, delete) is captured. Kept
apart from the document rows so a deleted quotation's history survives.

Event record shape:
    {
      "id": "<uuid4>",
      "at": "<UTC isoformat>",
      "doc_type": "quotation" | "invoice" | "receipt",
      "doc_no": "Q-JICP-26-01-1",
      "job_no": "JICP-26-01-1" | None,
      "project_name": "…" | None,        # invoices link to jobs by project
      "kind": "created" | "items_added" | "item_changed" | "client_changed" |
              "status" | "edited" | "signed" | "deleted",
      "detail": "…",                       # human-readable, e.g. item headings
      "count": 1,                          # items involved (for merging)
      "total": 50000.0 | None,             # document total after the change
      "currency": "MOP" | None,
    }
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from tinydb import Query, TinyDB

from storage.locked_storage import LockedJSONStorage

from shared.constants import QUOTATION_STORAGE_DIR

logger = logging.getLogger(__name__)

_DB_PATH = QUOTATION_STORAGE_DIR.parent / "history_storage" / "history.json"


class TinyDBHistoryStore:
    def __init__(self, path=_DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = TinyDB(str(path), storage=LockedJSONStorage, indent=2, ensure_ascii=False)
        self._table = self._db.table("events")

    def log(self, doc_type: str, doc_no: str, kind: str, *, job_no: Optional[str] = None,
            project_name: Optional[str] = None, detail: str = "", count: int = 1,
            total: Optional[float] = None, currency: Optional[str] = None,
            at: Optional[str] = None) -> None:
        """Record one change. Never raises: history must not break a save."""
        try:
            self._table.insert({
                "id": str(uuid4()),
                "at": at or datetime.now(timezone.utc).isoformat(),
                "doc_type": doc_type,
                "doc_no": doc_no,
                "job_no": job_no,
                "project_name": project_name,
                "kind": kind,
                "detail": detail,
                "count": count,
                "total": total,
                "currency": currency,
            })
        except Exception:
            logger.warning("history log failed (%s %s %s)", doc_type, doc_no, kind, exc_info=True)

    def has_created(self, doc_type: str, doc_no: str) -> bool:
        Q = Query()
        return bool(self._table.search((Q.doc_type == doc_type) & (Q.doc_no == doc_no) & (Q.kind == "created")))

    def for_job(self, job_no: str, project_name: str = "") -> List[Dict[str, Any]]:
        """A job's events, oldest first (by job_no, or project for invoices)."""
        Q = Query()
        cond = Q.job_no == job_no
        if project_name:
            cond = cond | (Q.project_name == project_name)
        return sorted(self._table.search(cond), key=lambda e: e.get("at") or "")


history_db = TinyDBHistoryStore()
