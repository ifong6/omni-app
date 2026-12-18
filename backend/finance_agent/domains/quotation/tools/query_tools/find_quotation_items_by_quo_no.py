"""
Query tool for fetching quotation items by quotation number.

Reads from the local TinyDB quotation store.
"""

from typing import List, Dict, Any

from storage.tinydb_quotation_store import quotation_db


def find_quotation_items_by_quo_no(quotation_no: str) -> List[Dict[str, Any]]:
    """
    Find all quotation items by quotation number.

    Args:
        quotation_no: The quotation number (e.g., "Q-JCP-25-01-1")

    Returns:
        list[dict]: Quotation item records (empty list if none found), each with
        quo_no, date_issued, client_name, project_name, project_item_description,
        sub_amount, total_amount, currency, revision, quantity, unit.
    """
    try:
        return quotation_db.find_items_by_quo_no(quotation_no)
    except Exception as e:
        print(f"[ERROR][find_quotation_items_by_quo_no] Failed to query quotation items: {e}")
        return []
