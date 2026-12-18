"""
Tool for updating quotation items in the local TinyDB quotation store.

Provides flexible updates for quotation items with optional item-level filtering.
"""

from datetime import date
import re
from typing import Any, Dict, List, Optional
from finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from finance_agent.utils.constants import ErrorMessages
from storage.tinydb_quotation_store import quotation_db


# ============================================================================
# Business Logic Functions
# ============================================================================

def _build_patch(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build the field patch dict from update params, with type conversions.
    """
    patch: Dict[str, Any] = {}

    field_mappings = {
        # Client details live on the quotation (there is no separate company
        # record) — these are shared across every line item of the quo_no.
        'client_name': str,
        'client_address': str,
        'client_phone': str,
        'project_item_description': str,
        'sub_amount': float,
        'quantity': float,
        'unit': str,
        # total_amount is not patchable: it is always the sum of the items'
        # sub_amounts (recomputed after every update).
        'currency': str,
        'revision': str,
    }

    for param_name, converter in field_mappings.items():
        if param_name in params:
            patch[param_name] = converter(params[param_name])

    # date_issued supports 'current'/'now' → today's ISO date
    if 'date_issued' in params:
        value = params['date_issued']
        patch['date_issued'] = date.today().isoformat() if value in ('current', 'now') else value

    return patch


# ============================================================================
# Item targeting
# ============================================================================

# A leading "2.1" / "3." number and a spoken "第一點" marker (the tool numbers points itself).
_LEADING_NO = re.compile(r"^\s*(?:\d+(?:\.\d+)*[.、)\s]*)?(?:第[一二三四五六七八九十\d]+點[，,：:、\s]*)?")


def _heading(text: Any) -> str:
    """An item's heading: the first line, without a leading number or the
    "：detail" part of a one-line item ("電力設施：用紅外線…" -> "電力設施")."""
    first = str(text or "").strip().splitlines()[0] if str(text or "").strip() else ""
    first = _LEADING_NO.sub("", first)
    return re.split(r"[:：]", first, maxsplit=1)[0].strip()


def _norm(text: Any) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def _items_overview(rows: List[Dict[str, Any]]) -> str:
    return "\n".join(
        f"  - item_id={r.get('id')} | {_heading(r.get('project_item_description'))} | sub_amount={r.get('sub_amount')}"
        for r in rows
    )


def _match_item(rows: List[Dict[str, Any]], item_id: Optional[str], description: Optional[str]):
    """The one row the update targets -> (row, None), or (None, error).
    A description matches the full text, else the heading, else a unique
    partial match — so "外牆及結構" finds "外牆及結構\\n2.1 …"."""
    if item_id:
        hit = [r for r in rows if str(r.get("id")) == str(item_id)]
    else:
        want = _norm(description)
        hit = [r for r in rows if _norm(r.get("project_item_description")) == want]
        if not hit:
            want_head = _norm(_heading(description))
            hit = [r for r in rows if want_head and _norm(_heading(r.get("project_item_description"))) == want_head]
        if not hit:
            hit = [r for r in rows if want and (want in _norm(r.get("project_item_description"))
                                                or _norm(_heading(r.get("project_item_description"))) in want)]
    if len(hit) == 1:
        return hit[0], None
    what = f"item_id={item_id}" if item_id else f"item_description={description!r}"
    reason = "matches no item" if not hit else f"matches {len(hit)} items"
    return None, (
        f"Error: {what} {reason} — NOTHING was updated. Retry with the item_id of the "
        f"item to change. The quotation's items:\n{_items_overview(rows)}"
    )


def _layout(no: int, heading: str, sub_points: Any) -> str:
    """Item text from a heading and sub-points: "heading\\n<no>.1 …\\n<no>.2 …"
    (numbered with the item's position; numbers the model added are dropped)."""
    points = [_LEADING_NO.sub("", str(p)).strip().rstrip("。．.；;，,、 ") for p in (sub_points or [])]
    points = [p for p in points if p]
    heading = re.sub(r"[:：]\s*$", "", str(heading or "").strip())
    return "\n".join([heading] + [f"{no}.{k} {p}" for k, p in enumerate(points, start=1)])


def _sync_total(quo_no: str) -> float:
    """total_amount = sum of every item's sub_amount, written to all rows."""
    rows = quotation_db.find_items_by_quo_no(quo_no)
    total = sum(float(r.get("sub_amount") or 0) for r in rows)
    quotation_db.update_items(quo_no=quo_no, patch={"total_amount": total})
    return total


def _format_update_response(rows: list[dict[str, Any]]) -> str:
    """Format success message with updated quotation item details."""
    result_message = f"Successfully updated {len(rows)} quotation item(s):\n"

    for row in rows:
        result_message += (
            f"  - ID={row.get('id')}, "
            f"Quo No={row.get('quo_no')}, "
            f"Item={row.get('project_item_description')}, "
            f"Sub Amount={row.get('sub_amount')}, "
            f"Quantity={row.get('quantity')}, "
            f"Unit={row.get('unit')}, "
            f"Total={row.get('total_amount')} {row.get('currency')}, "
            f"Revision={row.get('revision')}\n"
        )

    return result_message


# ============================================================================
# Main Tool Function
# ============================================================================

def update_quotation_tool(tool_input: Any) -> str:
    """
    Update existing quotation item(s) in the local store.

    Required Parameter (one of):
        - quo_no: Quotation number (e.g. 'Q-JCP-26-02-1'), OR
        - job_no: Job number (e.g. 'JCP-26-02-1') — resolved to the job's latest quotation

    Optional Filters (choose one to target specific items):
        - item_id: Update only the item with this ID
        - item_description: Update only items matching this description
        - (no filter): Update all items in the quotation

    Optional Fields to Update:
        - client_name, client_address, client_phone (client details shown on the
          quotation), project_item_description, sub_amount, quantity, unit,
          total_amount, currency, revision, date_issued ('current'/'now' for today)

    Returns:
        Success message with updated item details, or error message.
    """
    try:
        params = parse_tool_input(
            tool_input,
            tool_name="update_quotation_tool"
        )

        identifier = params.get('quo_no') or params.get('job_no')
        if not identifier:
            return "Error: provide quo_no or job_no to identify the quotation to update."

        quo_no = quotation_db.resolve_quo_no(identifier)
        if not quo_no:
            return ErrorMessages.RECORD_NOT_FOUND.format(
                tool="update_quotation_tool",
                entity="quotation item",
                field="quo_no",
                value=identifier
            )

        existing = quotation_db.find_items_by_quo_no(quo_no)
        if not existing:
            return ErrorMessages.RECORD_NOT_FOUND.format(
                tool="update_quotation_tool",
                entity="quotation item",
                field="quo_no",
                value=quo_no
            )

        patch = _build_patch(params)

        # Target one item (by id, or by its text/heading) — or all items.
        target = None
        if params.get('item_id') or params.get('item_description'):
            target, error = _match_item(existing, params.get('item_id'), params.get('item_description'))
            if error:
                return error

        # heading / sub_points -> the item text, laid out and numbered here.
        if 'heading' in params or 'sub_points' in params:
            if target is None:
                return ("Error: heading / sub_points need item_id or item_description to say which item — "
                        f"NOTHING was updated. The quotation's items:\n{_items_overview(existing)}")
            no = next(i for i, r in enumerate(existing, start=1) if r.get('id') == target.get('id'))
            current = str(target.get('project_item_description') or "")
            sub_points = params.get('sub_points')
            if sub_points is None:   # heading only: keep the current sub-point lines
                sub_points = [l for l in current.splitlines()[1:] if l.strip()]
            if isinstance(sub_points, str):
                sub_points = [sub_points]
            patch['project_item_description'] = _layout(no, params.get('heading') or _heading(current), sub_points)

        # unit_price -> the line subtotal (sub_amount = quantity x unit price).
        if 'unit_price' in params and 'sub_amount' not in patch:
            if target is None:
                return ("Error: unit_price needs item_id or item_description to say which item — "
                        f"NOTHING was updated. The quotation's items:\n{_items_overview(existing)}")
            quantity = patch.get('quantity', target.get('quantity') or 1)
            patch['sub_amount'] = float(params['unit_price']) * float(quantity or 1)

        if not patch:
            return ErrorMessages.NO_ITEMS_TO_UPDATE

        rows = quotation_db.update_items(
            quo_no=quo_no,
            patch=patch,
            item_id=target.get('id') if target else None,
        )
        total = _sync_total(quo_no)
        changed = [r for r in quotation_db.find_items_by_quo_no(quo_no)
                   if target is None or r.get('id') == target.get('id')]
        return _format_update_response(changed) + f"Quotation total is now {total}."

    except ToolInputError as e:
        return f"Error: {str(e)}"
    except Exception as e:
        error_msg = f"Unexpected error updating quotation: {str(e)}"
        print(f"[ERROR][update_quotation_tool] {error_msg}")
        return error_msg
