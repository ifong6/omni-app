"""
Tool for changing a quotation's remarks (備註).

Remarks are a template prop, not part of the item rows: one numbered block
("1. …；\n2. …。") saved as a document override. Written through the same
service the app's Edit Quotation sheet uses, so both stay consistent.

Adding to the remarks and replacing them are very different outcomes, so the
tool refuses to guess: without an explicit mode it changes nothing and hands
back the current remarks for the agent to ask the user.
"""

import re
from typing import Any

from finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from storage.tinydb_quotation_store import quotation_db

_REMARK_KEYS = ("remarks", "remark", "notes", "note", "terms")
# "1. ", "2、", "(3) ", "第一點，" … at the start of a line / point
_LINE_NO = re.compile(r"^\s*(?:\(?\d+[.、．)]\s*|第[一二三四五六七八九十\d]+[點点][，,：:、\s]*)")
_END = re.compile(r"[；;。.，,\s]+$")


def _current_remarks(quo_no: str) -> tuple[str, str]:
    """(prop key, current text) as the document shows it now."""
    from api.services.dashboard_service import render_quotation_document
    doc = render_quotation_document(quo_no) or {}
    data = doc.get("data") or {}
    key = next((k for k in _REMARK_KEYS if k in data), "remarks")
    return key, str(data.get(key) or "")


def _points(text_or_list: Any) -> list[str]:
    items = text_or_list if isinstance(text_or_list, list) else str(text_or_list or "").splitlines()
    out = []
    for item in items:
        line = _END.sub("", _LINE_NO.sub("", str(item))).strip()
        if line:
            out.append(line)
    return out


def _numbered(points: list[str]) -> str:
    return "\n".join(f"{n}. {p}{'。' if n == len(points) else '；'}" for n, p in enumerate(points, start=1))


def update_quotation_remarks_tool(tool_input: Any) -> str:
    try:
        params = parse_tool_input(tool_input, tool_name="update_quotation_remarks_tool")
    except ToolInputError as e:
        return f"Error: {e}"

    identifier = params.get("quo_no") or params.get("job_no")
    quo_no = quotation_db.resolve_quo_no(identifier) if identifier else None
    if not quo_no:
        return "Error: provide quo_no or job_no of an existing quotation."

    key, current = _current_remarks(quo_no)
    existing = _points(current)
    new = _points(params.get("points") or params.get("remarks") or [])
    if not new:
        return "Error: provide the new remark point(s) in points."

    mode = str(params.get("mode") or "").strip().lower()
    if mode not in ("append", "replace"):
        return (
            f"NEEDS THE USER'S CHOICE — nothing was changed. Quotation {quo_no} currently has "
            f"{len(existing)} remark(s):\n{current or '(none)'}\n"
            f"New point(s) from the user:\n" + "\n".join(f"- {p}" for p in new) + "\n"
            f"Ask the user whether to add the {len(new)} new point(s) after the existing remarks, "
            f"or replace all existing remarks with them (ask in the user's language, no English keywords)."
        )

    points = existing + new if mode == "append" else new
    text = _numbered(points)
    from api.services.quotation_document_service import edit_quotation
    result = edit_quotation(quo_no, fields={key: text})
    if result.get("error"):
        return f"Error: {result['error']}"
    return (
        f"Successfully updated the remarks of {quo_no} ({'added to' if mode == 'append' else 'replaced'}); "
        f"they now read:\n{text}"
    )
