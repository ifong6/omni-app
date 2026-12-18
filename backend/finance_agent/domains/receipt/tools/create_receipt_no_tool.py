"""Generate the next receipt number from an invoice / quotation / job number.

Convention: base = the shared job base (JCP-26-02), receipts are REC-{base}-{seq}
(REC-JCP-26-02-1, -2, ...). Accepts INV-…, Q-…, or a job number as the reference.
"""

import json
import re
from typing import Any

from storage.tinydb_receipt_store import receipt_db

_INV_BASE_RE = re.compile(r"^INV-(.+?)-\d+$", re.IGNORECASE)
_QUO_BASE_RE = re.compile(r"^Q-(.+?)-q?\d+$", re.IGNORECASE)
_SEQ_RE = re.compile(r"-(\d+)$")


def _derive_base(ref: str) -> str:
    ref = (ref or "").strip().strip('"').strip("'")
    for rx in (_INV_BASE_RE, _QUO_BASE_RE):
        m = rx.match(ref)
        if m:
            return m.group(1)
    # plain job number JCP-26-02-1 -> JCP-26-02
    return ref.rsplit("-", 1)[0] if "-" in ref else ref


def create_receipt_no_tool(tool_input: Any) -> dict:
    """
    Generate the next receipt number.

    Input: invoice number ("INV-JCP-26-02-1"), quotation number, or job number,
    as a plain string or {"invoice_no"/"quo_no"/"job_no": ...}.

    Returns: {"receipt_no": "REC-JCP-26-02-1"}
    """
    try:
        ref = tool_input
        if isinstance(tool_input, str):
            try:
                parsed = json.loads(tool_input)
                if isinstance(parsed, dict):
                    ref = parsed
            except json.JSONDecodeError:
                pass
        if isinstance(ref, dict):
            ref = ref.get("invoice_no") or ref.get("invoice_number") or ref.get("quo_no") or ref.get("job_no") or ""

        base = _derive_base(str(ref))
        if not base:
            return {"error": "an invoice / quotation / job number is required"}

        prefix = f"REC-{base}-"
        max_seq = 0
        for rec_no in receipt_db.list_rec_nos_with_prefix(prefix):
            m = _SEQ_RE.search(rec_no)
            if m:
                max_seq = max(max_seq, int(m.group(1)))
        return {"receipt_no": f"{prefix}{max_seq + 1}"}
    except Exception as e:
        return {"error": f"Unexpected error creating receipt number: {e}"}
