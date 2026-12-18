"""Tool for retrieving job numbers by client/company name (local TinyDB job store)."""

from storage.tinydb_job_store import job_db


def get_job_no_by_client_name_tool(client_name: str) -> str:
    """
    Fetch the job_no(s) for a given client/company from the local job store.

    Use this when the request names a CLIENT/company rather than a project
    (e.g. "make a quotation for CCC大樓業主"). Matching is fuzzy and
    case-insensitive (reuses the job store's client search).

    Args:
        client_name: The client/company name to search for.
            Examples: "CCC大樓業主", "澳門科技大學"

    Returns:
        str: The job number if the client has exactly one job, a "MULTIPLE:"
             line listing the client's jobs if several exist (ask the user which
             one — do NOT retry this tool), or a "NOT_FOUND" message otherwise.
    """
    matches = job_db.find_by_client((client_name or "").strip())
    if not matches:
        return (
            f"NOT_FOUND: no job found for client '{client_name}'. "
            "Do not retry — ask the user for the correct client or project name."
        )
    if len(matches) == 1:
        return matches[0].get("job_no") or ""
    listed = "; ".join(
        f"{m.get('job_no')} ({m.get('title')})" for m in matches
    )
    return (
        f"MULTIPLE: {client_name} has {len(matches)} jobs: {listed}. "
        "Ask the user which one — do not retry this tool."
    )
