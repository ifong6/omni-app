"""Generate the next invoice number from a quotation or job number.

Convention mirrors the quotation numbering: base = job number without its
trailing sequence (JCP-26-02-1 -> JCP-26-02), invoice numbers are
INV-{base}-{seq} (INV-JCP-26-02-1, -2, ...). Legacy letter suffixes
(Q-…-q1 / INV-…-i1) are still parsed.
"""

import json
import re
from typing import Any

from storage.tinydb_invoice_store import invoice_db

_QUO_BASE_RE = re.compile(r"^Q-(.+)-q?\d+$", re.IGNORECASE)
_SEQ_RE = re.compile(r"-i?(\d+)$", re.IGNORECASE)


def _derive_base(ref: str) -> str:
    """JCP-26-02 from either 'Q-JCP-26-02-q1' (quo_no) or 'JCP-26-02-1' (job_no)."""
    ref = (ref or "").strip().strip('"').strip("'")
    m = _QUO_BASE_RE.match(ref)
    if m:
        return m.group(1)
    if ref.upper().startswith("INV-"):
        ref = ref[4:]
    return ref.rsplit("-", 1)[0] if "-" in ref else ref


def create_invoice_no_tool(tool_input: Any) -> dict:
    """
    Generate the next invoice number.

    Input: quotation number ("Q-JCP-26-02-1") or job number ("JCP-26-02-1"),
    as a plain string or {"quo_no"/"job_no": ...}.

    Returns: {"invoice_no": "INV-JCP-26-02-1"}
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
            ref = ref.get("quo_no") or ref.get("quotation_no") or ref.get("job_no") or ""

        base = _derive_base(str(ref))
        if not base:
            return {"error": "quotation or job number is required"}

        prefix = f"INV-{base}-"
        max_seq = 0
        for inv_no in invoice_db.list_inv_nos_with_prefix(prefix):
            m = _SEQ_RE.search(inv_no)
            if m:
                max_seq = max(max_seq, int(m.group(1)))
        return {"invoice_no": f"{prefix}{max_seq + 1}"}
    except Exception as e:
        return {"error": f"Unexpected error creating invoice number: {e}"}
