"""Edit and sign a saved quotation's document (iOS Summary tab).

Two kinds of data back a rendered quotation (fill_and_render_quotation_tool):

* item rows in the quotation store — client, project, date, line items, total.
  Edits to these are written to the rows, so job pages, invoices and the agent
  see the same values.
* template props that are not part of the rows — remarks, company details,
  signature images and signature dates. These are kept per quotation as
  "document overrides" and merged over the template defaults on every render.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional

from storage.tinydb_quotation_store import quotation_db
from util_services.prompt_registry import quotation_signed_rule

# Props backed by the item rows — never stored as overrides (aliases included).
ROW_BACKED_PROPS = {
    "customer_name", "client_name", "customer_address", "client_address",
    "customer_phone", "client_phone", "quotation_number", "quotation_no", "quo_no",
    "quotation_date", "date", "date_issued", "project_name", "items", "project_items",
    "total_amount", "currency",
}
# Props the renderer owns.
_RESERVED_PROPS = {"interactive", "signature_map", "logo_map", "id", "status_before_signed", "signed"}

_FIELD_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_SIGNATURE_PREFIX = "data:image/png;base64,"
_MAX_SIGNATURE_CHARS = 2_000_000


def counts_as_signed(field_key: str) -> bool:
    """Is this signature box the one that makes a quotation `signed`
    (omni-staged.yaml -> quotation_fields.signed.signature_field_match)?"""
    return quotation_signed_rule().signature_field_match in (field_key or "").lower()


def is_signed(quo_no: str) -> bool:
    """quotation_fields.signed: the company representative's signature is present.
    Derived from the saved signature — never stored or set by hand."""
    signatures = quotation_db.get_overrides(quo_no).get("signature_map") or {}
    return any(counts_as_signed(key) and value for key, value in signatures.items())


def _sync_status(quo_no: str, overrides: Dict[str, Any]) -> None:
    """Keep the quotation status in step with `signed` when the YAML asks for it
    (on_true_status). Without one, signing only sets `signed` and the status stays."""
    rule = quotation_signed_rule()
    if not rule.on_true_status:
        quotation_db.set_overrides(quo_no, overrides)
        return
    rows = quotation_db.find_items_by_quo_no(quo_no)
    current = ((rows[0].get("status") if rows else None) or "CREATED").upper()
    if is_signed(quo_no):
        if current != rule.on_true_status:
            overrides["status_before_signed"] = current
            quotation_db.update_items(quo_no, {"status": rule.on_true_status})
    elif current == rule.on_true_status:
        previous = overrides.pop("status_before_signed", None) or rule.on_false_status
        quotation_db.update_items(quo_no, {"status": previous})
    quotation_db.set_overrides(quo_no, overrides)


def _render(quo_no: str) -> Dict[str, Any]:
    from api.services.dashboard_service import render_quotation_document
    return render_quotation_document(quo_no) or {"error": f"Quotation {quo_no} not found"}


def apply_overrides(quo_no: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Template props with the quotation's saved edits and signatures on top."""
    overrides = quotation_db.get_overrides(quo_no)
    if not overrides:
        return data
    merged = dict(data)
    for key, value in overrides.items():
        if key == "signature_map" and isinstance(value, dict):
            merged["signature_map"] = {**(merged.get("signature_map") or {}), **value}
        elif key not in ROW_BACKED_PROPS and key not in _RESERVED_PROPS:
            merged[key] = value
    return merged


def edit_quotation(
    quo_no: str,
    *,
    client_name: Optional[str] = None,
    client_address: Optional[str] = None,
    client_phone: Optional[str] = None,
    project_name: Optional[str] = None,
    date_issued: Optional[str] = None,
    items: Optional[List[Dict[str, Any]]] = None,
    fields: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Apply an edit and return the re-rendered document (or {"error"})."""
    rows = quotation_db.find_items_by_quo_no(quo_no)
    if not rows:
        return {"error": f"Quotation {quo_no} not found"}

    if items is not None:
        if not items:
            return {"error": "A quotation needs at least one item."}
        new_rows = []
        for item in items:
            description = (item.get("description") or "").strip()
            if not description:
                return {"error": "Every item needs a description."}
            quantity = float(item.get("quantity") or 0) or 1.0
            unit_price = float(item.get("unit_price") or 0)
            new_rows.append({
                "project_item_description": description,
                "quantity": quantity,
                "unit": (item.get("unit") or "").strip(),
                "sub_amount": round(quantity * unit_price, 2),
            })
        total = round(sum(r["sub_amount"] for r in new_rows), 2)
        for r in new_rows:
            r["total_amount"] = total
        quotation_db.replace_items(quo_no, new_rows)

    shared = {
        "client_name": client_name,
        "client_address": client_address,
        "client_phone": client_phone,
        "project_name": project_name,
        "date_issued": date_issued,
    }
    shared = {k: v.strip() for k, v in shared.items() if v is not None}
    if shared:
        quotation_db.update_items(quo_no, shared)

    if fields:
        overrides = quotation_db.get_overrides(quo_no)
        for key, value in fields.items():
            if not _FIELD_KEY_RE.match(key) or key in ROW_BACKED_PROPS or key in _RESERVED_PROPS:
                return {"error": f"Field '{key}' can't be edited here."}
            overrides[key] = value if isinstance(value, str) else str(value)
        quotation_db.set_overrides(quo_no, overrides)

    return _render(quo_no)


def sign_quotation(
    quo_no: str,
    field_key: str,
    image: Optional[str],
    signed_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Save (or, with image=None, clear) one signature and its date."""
    if not quotation_db.find_items_by_quo_no(quo_no):
        return {"error": f"Quotation {quo_no} not found"}
    if not _FIELD_KEY_RE.match(field_key or ""):
        return {"error": "Invalid signature field."}
    if not counts_as_signed(field_key):
        # Only the company representative signs in the app; the customer
        # signs the copy they receive.
        return {"error": "Only the company representative can sign in the app."}
    if image is not None:
        if not image.startswith(_SIGNATURE_PREFIX):
            return {"error": "Signature must be a PNG image."}
        if len(image) > _MAX_SIGNATURE_CHARS:
            return {"error": "Signature image is too large."}

    overrides = quotation_db.get_overrides(quo_no)
    signatures = dict(overrides.get("signature_map") or {})
    if image:
        signatures[field_key] = image
        overrides[f"{field_key}_date"] = (signed_date or date.today().isoformat()).strip()
    else:
        signatures.pop(field_key, None)
        overrides[f"{field_key}_date"] = ""
    overrides["signature_map"] = signatures
    quotation_db.set_overrides(quo_no, overrides)
    _sync_status(quo_no, overrides)   # status follows `signed` only if the YAML says so
    return _render(quo_no)
