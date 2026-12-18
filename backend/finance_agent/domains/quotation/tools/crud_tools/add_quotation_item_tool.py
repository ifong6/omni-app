"""
Tool for appending a NEW line item to an existing quotation.

update_quotation_tool only patches existing rows; this tool inserts a new item
row (inheriting the quotation's shared client/project header) and re-syncs the
shared total_amount across every row of the quotation.
"""

from typing import Any

from finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from finance_agent.utils.constants import ErrorMessages
from storage.tinydb_quotation_store import quotation_db
from finance_agent.domains.quotation.tools.crud_tools.extract_quotation_info_tool import _item_text, _MARKER
from finance_agent.domains.quotation.tools.crud_tools.update_quotation_tool import _LEADING_NO


def add_quotation_item_tool(tool_input: Any) -> str:
    """Append a new line item to an existing quotation and refresh its total.

    Required:
        - quo_no (e.g. 'Q-JCP-26-02-1') OR job_no (e.g. 'JCP-26-02-1'), and
        - heading (+ optional sub_points / numbered_points) — laid out and
          numbered with the item's position exactly like a freshly created item —
          or project_item_description (plain one-line text), and
        - unit_price (sub_amount = quantity x unit_price) or sub_amount
    Optional:
        - quantity (defaults to 1), unit (defaults to the quotation's existing
          unit or 'Lot'), currency (defaults to the quotation's currency)

    total_amount is shared across all line items, so it is recomputed as the sum
    of every item's sub_amount and written back to all rows.
    """
    try:
        params = parse_tool_input(tool_input, tool_name="add_quotation_item_tool")
    except ToolInputError as e:
        return f"Error: {e}"

    identifier = params.get("quo_no") or params.get("job_no")
    if not identifier:
        return "Error: provide quo_no or job_no to identify the quotation."

    quo_no = quotation_db.resolve_quo_no(identifier)
    if not quo_no:
        return ErrorMessages.RECORD_NOT_FOUND.format(
            tool="add_quotation_item_tool", entity="quotation", field="quo_no", value=identifier
        )

    if not quotation_db.find_items_by_quo_no(quo_no):
        return ErrorMessages.RECORD_NOT_FOUND.format(
            tool="add_quotation_item_tool", entity="quotation item", field="quo_no", value=quo_no
        )

    # Several new items in one call: {"quo_no": …, "items": [{heading, sub_points, unit_price, …}, …]}.
    # One call for all of them, so none is skipped between calls.
    items = params.get("items")
    if isinstance(items, list) and items:
        results = []
        for n, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                results.append(f"Item {n}: Error: each entry of items must be an object.")
                continue
            results.append(_add_one(quo_no, item))
        added = sum(1 for r in results if r.startswith("Added line item"))
        rows = quotation_db.find_items_by_quo_no(quo_no)
        total = rows[0].get("total_amount") if rows else None
        currency = rows[0].get("currency") if rows else ""
        summary = (f"Added {added} of {len(items)} new line item(s) to {quo_no}. Quotation now has "
                   f"{len(rows)} item(s); new total is {total} {currency}.")
        detail = "\n".join(f"- {r.splitlines()[0]}" for r in results)
        if added:
            summary = "Added line item(s): " + summary
        return f"{summary}\n{detail}\nCall fill_and_render_quotation_tool with '{quo_no}' to refresh the preview."
    return _add_one(quo_no, params)


def _add_one(quo_no: str, params: dict) -> str:
    """Insert one new item row (see add_quotation_item_tool)."""
    existing = quotation_db.find_items_by_quo_no(quo_no)

    # heading + sub_points -> same layout/numbering as items made at creation
    # (no = the new item's position); else plain project_item_description.
    heading = str(params.get("heading") or "").strip()
    if heading:
        sub_points = params.get("sub_points") or []
        if isinstance(sub_points, str):
            sub_points = [sub_points]
        # The user numbered the points when they said 第一點… (markers kept in the
        # input); the numbers themselves are ours.
        numbered = bool(params.get("numbered_points")) or any(_MARKER.match(str(p)) for p in sub_points)
        sub_points = [_LEADING_NO.sub("", str(p)) for p in sub_points]
        description = _item_text(len(existing) + 1, heading, sub_points, numbered)
    else:
        description = (
            params.get("project_item_description") or params.get("item_description") or ""
        ).strip()
    if not description:
        return "Error: provide heading (and sub_points) or project_item_description for the new line item."

    try:
        quantity = float(params.get("quantity") or 1)
    except (TypeError, ValueError):
        quantity = 1.0

    try:
        if "unit_price" in params:
            sub_amount = float(params["unit_price"] or 0) * quantity
        elif "sub_amount" in params:
            sub_amount = float(params["sub_amount"] or 0)
        else:
            return "Error: provide unit_price (or sub_amount) for the new line item."
    except (TypeError, ValueError):
        return "Error: unit_price / sub_amount must be a number."

    # Inherit the shared header (client + project + revision) from the quotation.
    base = existing[0]
    unit = params.get("unit") or base.get("unit") or "Lot"
    currency = params.get("currency") or base.get("currency")

    new_total = sum(float(r.get("sub_amount") or 0) for r in existing) + sub_amount

    record = {
        "quo_no": quo_no,
        "job_no": base.get("job_no"),
        "status": base.get("status"),
        "date_issued": base.get("date_issued"),
        "client_name": base.get("client_name"),
        "client_address": base.get("client_address"),
        "client_phone": base.get("client_phone"),
        "project_name": base.get("project_name"),
        "project_item_description": description,
        "sub_amount": sub_amount,
        "total_amount": new_total,
        "currency": currency,
        "revision": base.get("revision"),
        "quantity": quantity,
        "unit": unit,
    }

    inserted = quotation_db.insert_items([record])
    if not inserted:
        return "Error: failed to insert the new quotation item."

    # total_amount is shared across all rows — sync every row to the new total.
    quotation_db.update_items(quo_no=quo_no, patch={"total_amount": new_total})

    return (
        f"Added line item '{description}' ({sub_amount} {currency}) to {quo_no}. "
        f"Quotation now has {len(existing) + 1} item(s); new total is {new_total} {currency}. "
        f"Call fill_and_render_quotation_tool with '{quo_no}' to refresh the preview."
    )
