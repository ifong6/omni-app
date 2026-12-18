"""Read-only job lookup tools for the `job:query` workflow (omni-staged.yaml)."""

import json
from typing import Any, Dict, List

from langchain_core.tools import Tool

from finance_agent.utils.tool_input_parser import ToolInputError, parse_tool_input
from storage.tinydb_job_store import job_db
from util_services.prompt_registry import find_job_type, job_types

_MAX_ROWS = 30
_CLOSED_STATUSES = {"COMPLETED", "CANCELLED", "CLOSED", "DELETED"}
_FIELDS = ("job_no", "title", "client", "job_type", "status", "quotation_status", "date_created", "due_date",
           "date_completed")


def _summary(job: Dict[str, Any]) -> Dict[str, Any]:
    return {k: job.get(k) for k in _FIELDS}


def _params(tool_input: Any) -> Dict[str, Any]:
    if tool_input in (None, "", "{}", "None", "null"):
        return {}
    try:
        return parse_tool_input(tool_input, tool_name="list_jobs_tool")
    except ToolInputError:
        # Bare string: treat it as a free-text search term.
        return {"search": str(tool_input).strip().strip("'\"")}


def list_jobs_tool(tool_input: Any = None) -> str:
    """List jobs, newest first, with optional filters."""
    p = _params(tool_input)
    job_no = (p.get("job_no") or "").strip()
    if job_no:
        job = job_db.find_by_job_no(job_no)
        rows: List[Dict[str, Any]] = [job] if job else []
    else:
        jt = find_job_type(p.get("job_type"))   # accepts id, label or prefix
        rows = job_db.list_all(job_type=jt.id if jt else None)
        client = (p.get("client") or "").strip().lower()
        if client:
            rows = [r for r in rows if client in (r.get("client") or "").lower()]
        search = (p.get("search") or "").strip().lower()
        if search:
            rows = [
                r for r in rows
                if search in (r.get("title") or "").lower()
                or search in (r.get("client") or "").lower()
                or search in (r.get("job_no") or "").lower()
            ]
        status = (p.get("status") or "").strip().lower()
        if status:
            rows = [r for r in rows if status == (r.get("status") or "").lower()]
        if str(p.get("active_only", "")).lower() in {"true", "1", "yes"}:
            rows = [r for r in rows if (r.get("status") or "").upper() not in _CLOSED_STATUSES]

    return json.dumps(
        {
            "total": len(rows),
            "shown": min(len(rows), _MAX_ROWS),
            "jobs": [_summary(r) for r in rows[:_MAX_ROWS]],
        },
        ensure_ascii=False,
        default=str,
    )


job_query_tools = [
    Tool(
        name="list_jobs_tool",
        func=list_jobs_tool,
        description=(
            "Look up existing jobs (read-only), newest first. Input: JSON object, all keys optional: "
            "job_no (exact job number), client (client/company name, partial match), "
            "search (free text matched against title, client and job number), "
            "job_type (" + " or ".join(f"'{t.id}'" for t in job_types().types) + "), "
            "status (exact stored status, e.g. NEW, COMPLETED), "
            "active_only (true = only jobs that are not completed/cancelled; use this for 'active', "
            "'open', 'ongoing' or 'current' jobs). Pass {} to list all jobs. "
            "Returns total count and up to 30 jobs."
        ),
    ),
]
