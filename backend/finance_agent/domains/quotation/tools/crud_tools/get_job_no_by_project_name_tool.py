"""Tool for retrieving job numbers by project name (local TinyDB job store)."""

from storage.tinydb_job_store import job_db


def get_job_no_by_project_name_tool(project_name: str) -> str:
    """
    Fetch the job_no for a given project title from the local job store.

    Jobs are stored in TinyDB (data_local_storage/job_storage/jobs.json). Matching
    is fuzzy and case-insensitive, so "ccc大樓" finds "CCC大樓-外牆航拍檢測".

    Args:
        project_name: The project title/name to search for (fuzzy match)
            Examples: "美高梅-頂燈支架計算", "結構安全檢測", "ccc大樓"

    Returns:
        str: The job number if exactly one matches (e.g., "JCP-25-01-1"),
             a "MULTIPLE:" line listing candidates if several match (ask the
             user which one — do NOT retry this tool), or a "NOT_FOUND" message
             if nothing matches.
    """
    matches = job_db.find_all_by_title((project_name or "").strip())
    if not matches:
        return (
            f"NOT_FOUND: no job matches project '{project_name}'. "
            "Do not retry — ask the user for the correct project or client name."
        )
    if len(matches) == 1:
        return matches[0].get("job_no") or ""
    listed = "; ".join(
        f"{m.get('job_no')} ({m.get('title')})" for m in matches
    )
    return (
        f"MULTIPLE: {len(matches)} jobs match '{project_name}': {listed}. "
        "Ask the user which one — do not retry this tool."
    )
