"""
Tool for changing who signs a quotation — the caption under each signature line.

The template ships a default caption per side (e.g. 客戶簽名 / 公司代表), but the
real signatory differs from job to job: 管理機關主席簽名確認 on the client side,
技術員 陳大文 on ours. Each caption is a template prop (customer_signer /
company_signer) saved as a per-quotation override, through the same service
the app's Edit Quotation sheet uses.
"""

from typing import Any

from finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from storage.tinydb_quotation_store import quotation_db

_SIDES = {
    "customer_signer": ("customer_signer", "client_signer", "customer", "client"),
    "company_signer": ("company_signer", "our_signer", "company"),
}


def _current(quo_no: str) -> dict:
    from api.services.dashboard_service import render_quotation_document
    data = (render_quotation_document(quo_no) or {}).get("data") or {}
    return {key: str(data.get(key) or "") for key in _SIDES}


def update_quotation_signer_tool(tool_input: Any) -> str:
    try:
        params = parse_tool_input(tool_input, tool_name="update_quotation_signer_tool")
    except ToolInputError as e:
        return f"Error: {e}"

    identifier = params.get("quo_no") or params.get("job_no")
    quo_no = quotation_db.resolve_quo_no(identifier) if identifier else None
    if not quo_no:
        return "Error: provide quo_no or job_no of an existing quotation."

    fields = {}
    for key, aliases in _SIDES.items():
        value = next((params[a] for a in aliases if params.get(a) not in (None, "")), None)
        if value is not None:
            fields[key] = str(value).strip()
    if not fields:
        return ("Error: provide customer_signer (the client side's caption) and/or company_signer "
                "(our side's caption).")

    from api.services.quotation_document_service import edit_quotation
    result = edit_quotation(quo_no, fields=fields)
    if result.get("error"):
        return f"Error: {result['error']}"
    now = _current(quo_no)
    return (
        f"Successfully updated the signature captions of {quo_no}; they now read: "
        f"client side 「{now['customer_signer']}」, our side 「{now['company_signer']}」."
    )
