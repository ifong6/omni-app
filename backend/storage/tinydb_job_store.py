"""TinyDB-backed job store.

Single JSON file at data_local_storage/job_storage/jobs.json.

Job record shape:
    {
      "id": "<uuid4>",
      "job_no": "JCP-26-01-1",
      "job_type": <job type id from omni-staged.yaml job_types, e.g. "DESIGN">,
      "title": "...",
      "client": "Acme Ltd.",
      "status": "NEW",
      "quotation_status": "NOT_CREATED" | None,
      "date_created": "<isoformat>"
    }
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from tinydb import Query, TinyDB

from storage.locked_storage import LockedJSONStorage

from shared.constants import JOB_STORAGE_DIR


_DB_PATH = JOB_STORAGE_DIR / "jobs.json"



def _squash(text) -> str:
    """Lower-case with all whitespace removed, for name matching."""
    return "".join(str(text or "").split()).lower()

class TinyDBJobStore:
    """Minimal JSON-backed job store for MVP end-to-end flow."""

    def __init__(self, path=_DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = TinyDB(str(path), storage=LockedJSONStorage, indent=2, ensure_ascii=False)
        self._table = self._db.table("jobs")

    # ---- writes -----------------------------------------------------

    def create(self, job: Dict[str, Any]) -> Dict[str, Any]:
        record = {
            "id": job.get("id") or str(uuid4()),
            "job_no": job.get("job_no"),
            "job_type": (job.get("job_type") or "").upper(),
            "title": job.get("title", ""),
            "client": job.get("client", ""),
            "status": job.get("status", "NEW"),
            "quotation_status": job.get("quotation_status"),
            "date_created": job.get("date_created") or datetime.now(timezone.utc).isoformat(),
            # Deadline (YYYY-MM-DD, optional) and when the job was completed.
            "due_date": job.get("due_date"),
            "date_completed": job.get("date_completed"),
        }
        self._table.insert(record)
        return record

    def update_by_id(self, job_id: str, patch: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        clean = {k: v for k, v in patch.items() if v is not None}
        if not clean:
            return self.find_by_id(job_id)
        # Completing a job records when (reports: "jobs completed this month"); reopening clears it.
        status = str(clean.get("status") or "").upper()
        if status == "COMPLETED" and "date_completed" not in clean:
            current = self.find_by_id(job_id) or {}
            if (current.get("status") or "").upper() != "COMPLETED":
                clean["date_completed"] = datetime.now(timezone.utc).isoformat()
        elif status and status != "COMPLETED":
            clean["date_completed"] = ""
        Job = Query()
        updated_ids = self._table.update(clean, Job.id == job_id)
        if not updated_ids:
            return None
        return self.find_by_id(job_id)

    def delete_by_id(self, job_id: str) -> bool:
        Job = Query()
        removed = self._table.remove(Job.id == job_id)
        return bool(removed)

    # ---- reads ------------------------------------------------------

    def find_by_id(self, job_id: str) -> Optional[Dict[str, Any]]:
        Job = Query()
        rows = self._table.search(Job.id == job_id)
        return rows[0] if rows else None

    def find_by_job_no(self, job_no: str) -> Optional[Dict[str, Any]]:
        Job = Query()
        rows = self._table.search(Job.job_no == job_no)
        return rows[0] if rows else None

    def find_by_title(self, title: str) -> Optional[Dict[str, Any]]:
        """Most-recently-created job whose title matches (exact), or None."""
        Job = Query()
        rows = self._table.search(Job.title == title)
        if not rows:
            return None
        return sorted(rows, key=lambda r: r.get("date_created", ""), reverse=True)[0]

    def find_all_by_title(self, query: str) -> List[Dict[str, Any]]:
        """Jobs whose title fuzzily matches `query`, newest first.

        Case- and space-insensitive (dictation gives "CCC" where the job says
        "C C C" and vice versa); matches when the normalized query is a substring of the
        title OR the title is a substring of the query (so "ccc大樓" finds
        "CCC大樓-外牆航拍檢測", and an over-long item string still matches a
        shorter title). Empty query returns []."""
        needle = _squash(query)
        if not needle:
            return []
        Job = Query()
        rows = self._table.search(
            Job.title.test(
                lambda t: bool(t) and (needle in _squash(t) or _squash(t) in needle)
            )
        )
        return sorted(rows, key=lambda r: r.get("date_created", ""), reverse=True)

    def find_best_by_title(self, query: str) -> Optional[Dict[str, Any]]:
        """Most-recently-created job whose title fuzzily matches, or None."""
        rows = self.find_all_by_title(query)
        return rows[0] if rows else None

    def list_all(self, job_type: Optional[str] = None) -> List[Dict[str, Any]]:
        if job_type:
            Job = Query()
            rows = self._table.search(Job.job_type == job_type.upper())
        else:
            rows = self._table.all()
        return sorted(rows, key=lambda r: r.get("date_created", ""), reverse=True)

    def find_by_client(
        self,
        client: str,
        job_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        Job = Query()
        needle = _squash(client)
        rows = self._table.search(
            Job.client.test(lambda c: bool(needle) and needle in _squash(c))
        )
        if job_type:
            jt = job_type.upper()
            rows = [r for r in rows if r.get("job_type") == jt]
        return sorted(rows, key=lambda r: r.get("date_created", ""), reverse=True)


# Module-level singleton — import as `from storage.tinydb_job_store import job_db`.
job_db = TinyDBJobStore()
