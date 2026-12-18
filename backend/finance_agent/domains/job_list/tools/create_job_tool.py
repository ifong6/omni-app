import json
from typing import Any

from finance_agent.models.job import CreateJobResponse
from finance_agent.utils.constants import JobStatus
from finance_agent.utils.tool_input_parser import ToolInputError, parse_tool_input
from storage.tinydb_job_store import job_db
from finance_agent.domains.job_list.job_numbering import parse_job_no
from util_services import language
from util_services.prompt_registry import classify_job_type, job_type_ids


def _fail(status: int, message: str) -> str:
    return json.dumps(
        CreateJobResponse(
            status_code=status,
            success=False,
            message=message,
            validated=False,
        ).model_dump(mode="json"),
        ensure_ascii=False,
    )


def _iso_date(value: Any):
    """A due date as YYYY-MM-DD, or None when missing / unreadable."""
    from datetime import date as _date
    try:
        return _date.fromisoformat(str(value).strip()[:10]).isoformat() if value else None
    except ValueError:
        return None


def create_job_tool(tool_input: Any) -> str:
    """Create a new job record in the local TinyDB job store.

    Args:
        tool_input: {"job_type": <job type id from omni-staged.yaml job_types>, "job_title": str,
                     "client": str, "job_no": str (optional)}
    """
    try:
        params = parse_tool_input(
            tool_input,
            required_keys=["job_type", "job_title", "client"],
            tool_name="create_job_tool",
        )
    except ToolInputError as e:
        return _fail(400, f"Error: {e}")

    # Save names exactly as the user typed them (the agent may have switched
    # some characters to the other Chinese script).
    title = language.as_user_wrote(params.get("job_title"))
    client = language.as_user_wrote(params.get("client") or "") or ""
    job_no = (params.get("job_no") or "").strip() or None

    # Type follows the title keywords (omni-staged.yaml job_types), and the job
    # number's prefix must belong to that type — e.g. 外牆拍攝檢測 is INSPECTION,
    # so it must be JICP-..., never JCP-....
    jt = classify_job_type(title, params.get("job_type"))
    if jt is None:
        return _fail(400, f"job_type must be one of {job_type_ids()}, got '{params.get('job_type')}'")
    if job_no:
        parsed = parse_job_no(job_no)
        if parsed is None:
            return _fail(400, f"job_no '{job_no}' is not in the configured format; call create_job_number_tool first.")
        if parsed["prefix"] != jt.prefix:
            return _fail(
                400,
                f"job_no '{job_no}' has prefix {parsed['prefix']} but '{title}' is a {jt.id} job "
                f"(prefix {jt.prefix}). Call create_job_number_tool again with job_type {jt.id}.",
            )
    job_type = jt.id

    try:
        record = job_db.create({
            "job_no": job_no,
            "job_type": job_type,
            "title": title,
            "client": client,
            "status": JobStatus.NEW.value,
            "due_date": _iso_date(params.get("due_date")),
        })
    except Exception as e:
        return _fail(500, f"Unexpected error creating job: {e}")

    validated = job_db.find_by_id(record["id"]) is not None
    return json.dumps(
        CreateJobResponse(
            status_code=200 if validated else 500,
            success=validated,
            message=(
                f"Successfully created and validated {job_type} job"
                if validated
                else f"Job created but validation failed for {job_type} job"
            ),
            job_no=record.get("job_no"),
            title=record.get("title"),
            validated=validated,
        ).model_dump(mode="json"),
        ensure_ascii=False,
    )
