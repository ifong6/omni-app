"""
Tool for reporting a quotation's real-world lifecycle event (sent to client /
signed by client) — NOT for editing quotation content.

Delegates to api.services.quotation_status_service.set_quotation_status, the
single write path also used by the dashboard's REST status endpoint, so a chat
command and a UI button always agree on validation and end state.
"""

from typing import Any

from finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from api.services.quotation_status_service import set_quotation_status


def update_quotation_status_tool(tool_input: Any) -> str:
    """
    Change a quotation's lifecycle status.

    Required:
        - quo_no (e.g. 'Q-JCP-26-02-1') OR job_no (e.g. 'JCP-26-02-1'), and
        - status: 'ISSUED' (sent to client) or 'ACCEPTED' (the client signed it back).
          Our own signature is not a status: it is drawn in the app.

    Returns:
        Human-readable success message, or an error message (e.g. if the
        transition isn't allowed from the quotation's current status).
    """
    try:
        params = parse_tool_input(tool_input, tool_name="update_quotation_status_tool")
    except ToolInputError as e:
        return f"Error: {str(e)}"

    identifier = params.get('quo_no') or params.get('job_no')
    if not identifier:
        return "Error: provide quo_no or job_no to identify the quotation."

    status = params.get('status')
    if not status:
        return "Error: provide status ('ISSUED' or 'ACCEPTED')."

    result = set_quotation_status(identifier, str(status).upper())
    if result.get("error"):
        return f"Error: {result['error']}"

    quo_no = result["quo_no"]
    new_status = result["status"]
    if new_status == "ISSUED":
        return f"Marked {quo_no} as ISSUED (sent to client)."
    if new_status == "ACCEPTED":
        return f"Marked {quo_no} as ACCEPTED (the client signed it back). The job is now in progress."
    return f"Marked {quo_no} as {new_status}."
