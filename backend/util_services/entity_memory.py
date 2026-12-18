"""Entity memory: the jobs / quotations / invoices / receipts a conversation is working on.

Memory key `finance_entities` (FinanceAgentState) — one list per entity type,
most recent first, because the user may handle several at once:

    {
      "jobs":       [{"job_no": "JCP-26-01-1", "title": "外牆拍攝檢測", "client": "明星係a B c公司", "status": "NEW"}],
      "quotations": [{"quo_no": "Q-JCP-26-01-1", "job_no": "JCP-26-01-1", "status": "CREATED"}],
      "invoices":   [],
      "receipts":   [],
    }

Filled automatically from every finance tool result (`capture`, called by the
ReAct loop), so lookups ("show my active jobs") count as much as creates.
Stored per session_id next to the conversation window
(./conversation_memory.sqlite), so it survives a server restart. Size and types
come from omni-staged.yaml -> memory.entities.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from typing import Any, Dict, Iterator, List, Optional, Tuple

from shared.constants import BACKEND_DIR
from util_services.prompt_registry import entity_memory, trace

_DB_PATH = str(BACKEND_DIR / "conversation_memory.sqlite")
_lock = threading.Lock()
_conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
_conn.execute(
    """
    CREATE TABLE IF NOT EXISTS finance_entities (
        session_id   TEXT NOT NULL,
        entity_type  TEXT NOT NULL,
        entity_id    TEXT NOT NULL,
        data         TEXT NOT NULL,
        seq          INTEGER NOT NULL,
        PRIMARY KEY (session_id, entity_type, entity_id)
    )
    """
)
_conn.commit()

# entity type -> (id field, alternative id fields, {stored field: source fields})
_SPECS: Dict[str, Tuple[str, Tuple[str, ...], Dict[str, Tuple[str, ...]]]] = {
    "receipts": ("receipt_no", (), {
        "receipt_no": ("receipt_no",), "invoice_no": ("invoice_no",), "quo_no": ("quo_no", "quotation_no"),
        "job_no": ("job_no",), "client": ("client_name", "received_from", "customer_name"),
        "amount": ("amount", "receipt_amount", "total_amount"), "status": ("status",),
    }),
    "invoices": ("invoice_no", (), {
        "invoice_no": ("invoice_no",), "quo_no": ("quo_no", "quotation_no"), "job_no": ("job_no",),
        "client": ("client_name", "customer_name"), "amount": ("total_amount", "amount"), "status": ("status",),
    }),
    "quotations": ("quo_no", ("quotation_no",), {
        "quo_no": ("quo_no", "quotation_no"), "job_no": ("job_no",), "project": ("project_name",),
        "client": ("client_name", "customer_name"), "status": ("status",), "revision": ("revision", "revision_str"),
        "total": ("total_amount",),
    }),
    "jobs": ("job_no", (), {
        "job_no": ("job_no",), "title": ("title", "project", "project_name"),
        "client": ("client", "client_name", "customer_name"), "status": ("status",),
    }),
}


# --------------------------------------------------------------------------
# Extraction from tool results
# --------------------------------------------------------------------------

def _walk(value: Any, depth: int = 0) -> Iterator[dict]:
    """Every dict inside a tool result (JSON strings are parsed)."""
    if depth > 6:
        return
    if isinstance(value, str):
        text = value.strip()
        if text[:1] in "{[":
            try:
                yield from _walk(json.loads(text), depth + 1)
            except ValueError:
                pass
        return
    if isinstance(value, dict):
        yield value
        for v in value.values():
            yield from _walk(v, depth + 1)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _walk(v, depth + 1)


def _pick(row: dict, keys: Tuple[str, ...]) -> Optional[str]:
    for k in keys:
        v = row.get(k)
        if v not in (None, "", [], {}):
            return v if isinstance(v, (int, float)) else str(v).strip()
    return None


def extract(result: Any) -> List[Tuple[str, str, dict]]:
    """(type, id, fields) for each entity found in a tool result, in order."""
    found: List[Tuple[str, str, dict]] = []
    for row in _walk(result):
        if row.get("error"):
            continue
        for etype, (id_key, alt_ids, fields) in _SPECS.items():
            entity_id = _pick(row, (id_key, *alt_ids))
            if not isinstance(entity_id, str) or not entity_id:
                continue
            data = {k: v for k, src in fields.items() if (v := _pick(row, src)) is not None}
            found.append((etype, entity_id, data))
            # A quotation/invoice/receipt row also points at its job.
            if etype != "jobs" and isinstance(job_no := data.get("job_no"), str):
                found.append(("jobs", job_no, {"job_no": job_no}))
            break   # most specific type wins (receipt > invoice > quotation > job)
    return found


# --------------------------------------------------------------------------
# Store
# --------------------------------------------------------------------------

def remember(session_id: Optional[str], found: List[Tuple[str, str, dict]]) -> None:
    """Upsert entities; the first one in `found` ends up most recent."""
    if not session_id or not found:
        return
    cfg = entity_memory()
    allowed = set(cfg.types)
    with _lock:
        top = _conn.execute(
            "SELECT COALESCE(MAX(seq), 0) FROM finance_entities WHERE session_id = ?", (session_id,)
        ).fetchone()[0]
        n = len(found)
        for i, (etype, entity_id, data) in enumerate(found):
            if etype not in allowed:
                continue
            row = _conn.execute(
                "SELECT data FROM finance_entities WHERE session_id = ? AND entity_type = ? AND entity_id = ?",
                (session_id, etype, entity_id),
            ).fetchone()
            merged = {**(json.loads(row[0]) if row else {}), **data}
            _conn.execute(
                """
                INSERT INTO finance_entities (session_id, entity_type, entity_id, data, seq)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (session_id, entity_type, entity_id)
                DO UPDATE SET data = excluded.data, seq = excluded.seq
                """,
                (session_id, etype, entity_id, json.dumps(merged, ensure_ascii=False), top + n - i),
            )
        for etype in allowed:
            _conn.execute(
                """
                DELETE FROM finance_entities
                WHERE session_id = ? AND entity_type = ? AND entity_id NOT IN (
                    SELECT entity_id FROM finance_entities WHERE session_id = ? AND entity_type = ?
                    ORDER BY seq DESC LIMIT ?
                )
                """,
                (session_id, etype, session_id, etype, cfg.max_per_type),
            )
        _conn.commit()
    trace("entities", session=session_id, captured=[f"{t}:{i}" for t, i, _ in found][:8])


def capture(session_id: Optional[str], tool_result: Any) -> None:
    """Remember every entity in one tool result. Never raises."""
    try:
        remember(session_id, extract(tool_result))
    except Exception as exc:  # memory must never break a finance run
        print(f"[entity_memory] capture skipped: {exc}")


def get(session_id: Optional[str]) -> Dict[str, List[dict]]:
    """{type: [entity, ...]} for the session, most recent first; every type present."""
    out: Dict[str, List[dict]] = {t: [] for t in entity_memory().types}
    if not session_id:
        return out
    with _lock:
        rows = _conn.execute(
            "SELECT entity_type, data FROM finance_entities WHERE session_id = ? ORDER BY seq DESC",
            (session_id,),
        ).fetchall()
    for etype, data in rows:
        if etype in out:
            out[etype].append(json.loads(data))
    return out


def clear(session_id: str) -> None:
    with _lock:
        _conn.execute("DELETE FROM finance_entities WHERE session_id = ?", (session_id,))
        _conn.commit()


def format_entities(entities: Optional[Dict[str, List[dict]]]) -> str:
    """Prompt-ready text of the entity memory."""
    lines: List[str] = []
    for etype, items in (entities or {}).items():
        if not items:
            continue
        lines.append(f"{etype}:")
        for e in items:
            ident = next(iter(e.values()), "")
            rest = " · ".join(f"{k}={v}" for k, v in e.items() if v != ident)
            lines.append(f"  - {ident}" + (f" ({rest})" if rest else ""))
    return "\n".join(lines) if lines else "(none yet)"


def prompt_hint(entities: Optional[Dict[str, List[dict]]]) -> str:
    """Block appended to the finance agent's input ("" when nothing is remembered)."""
    text = format_entities(entities)
    if text == "(none yet)":
        return ""
    return (
        "\n\n[ENTITIES IN THIS CONVERSATION] (most recent first — \"this job\" / \"that quotation\" "
        "means the first matching entry; copy numbers exactly, never invent one):\n" + text
    )
