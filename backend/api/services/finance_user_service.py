"""
Finance User Service — repo access + response shaping for finance user operations.
"""
from typing import Any, Dict, Optional, Tuple

from database.supabase.repo.finance_user_repo import FinanceUserRepo

_repo = FinanceUserRepo()


def _shape_template_status(row: dict) -> dict:
    """Shape a finance-user row into the standard template-status payload."""
    return {
        "quotation_template_status": row.get("quotation_template_status", "missing"),
        "invoice_template_status": row.get("invoice_template_status", "missing"),
        "receipt_template_status": row.get("receipt_template_status", "missing"),
        "is_app_unlocked": row.get("is_app_unlocked", False),
    }


def get_template_status(user_id: str) -> Tuple[Dict[str, Any], int]:
    row = _repo.get_template_status(user_id)
    if not row:
        return {"error": "Could not retrieve user record"}, 500
    return _shape_template_status(row), 200


def assign_defaults(user_id: str) -> Tuple[Dict[str, Any], int]:
    row = _repo.assign_defaults(user_id)
    if not row:
        return {"error": "Failed to assign defaults"}, 500
    return _shape_template_status(row), 200


def upload_template(
    user_id: str,
    doc_type: str,
    temp_path: Any,
) -> Tuple[Dict[str, Any], int]:
    # TODO: persist the uploaded template file (e.g. via template_engine extract flow)
    # For now, just mark the status as 'uploaded'
    row = _repo.update_template_status(user_id, doc_type, "uploaded")
    result = _shape_template_status(row)
    result["message"] = f"{doc_type} template uploaded"
    return result, 200
