import json
from datetime import datetime, timezone
from typing import Any, Dict

from finance_agent.models.job import UpdateJobResponse
from finance_agent.utils.tool_input_parser import ToolInputError, parse_tool_input
from storage.tinydb_job_store import job_db


_UPDATABLE_FIELDS = {
    "title",
    "status",
    "job_no",
    "quotation_status",
    "quotation_issued_at",
    "client",
    "due_date",
}


def _fail(status: int, message: str) -> str:
    return json.dumps(
        UpdateJobResponse(
            status_code=status,
            success=False,
            message=message,
            validated=False,
        ).model_dump(mode="json"),
        ensure_ascii=False,
    )


def _normalize_patch(params: Dict[str, Any]) -> Dict[str, Any]:
    patch: Dict[str, Any] = {}
    # `new_title` is the LLM-facing rename; internally we always write `title`.
    if params.get("new_title"):
        patch["title"] = params["new_title"]
    for field in _UPDATABLE_FIELDS:
        if field in params and params[field] is not None:
            patch[field] = params[field]
    if patch.get("quotation_issued_at") in {"current", "now"}:
        patch["quotation_issued_at"] = datetime.now(timezone.utc).isoformat()
    return patch


def update_job_tool(tool_input: Any) -> str:
    """Update a job identified by job_no (preferred) or title.

    Args:
        tool_input: {"job_no": str, "title": str, "new_title": str,
                     "status": str, "quotation_status": str,
                     "quotation_issued_at": str ("current"|"now"|iso)}
            At least one of job_no or title must be provided.
    """
    try:
        params = parse_tool_input(tool_input, required_keys=[], tool_name="update_job_tool")
    except ToolInputError as e:
        return _fail(400, f"Error: {e}")

    job_no = params.get("job_no")
    title = params.get("title")
    if not job_no and not title:
        return _fail(400, "Either job_no or title is required to locate the job")

    if job_no:
        target = job_db.find_by_job_no(job_no)
    else:
        matches = [j for j in job_db.list_all() if j.get("title") == title]
        target = matches[0] if matches else None

    if not target:
        return _fail(404, f"Job not found (job_no={job_no!r}, title={title!r})")

    patch = _normalize_patch(params)
    if not patch:
        return _fail(400, "No updatable fields provided")

    updated = job_db.update_by_id(target["id"], patch)
    if not updated:
        return _fail(500, "Update failed after locating job")

    return json.dumps(
        UpdateJobResponse(
            status_code=200,
            success=True,
            message=f"Successfully updated {updated.get('job_type', '')} job",
            job_no=updated.get("job_no"),
            title=updated.get("title"),
            validated=True,
        ).model_dump(mode="json"),
        ensure_ascii=False,
    )
