"""Omni chat sessions (POC): one plain JSON file per conversation.

    data_local_storage/chat_storage/<session_id>.json

Each file holds the client's full chat snapshot (messages, document cards,
confirmations, steps, finance context) exactly as the app sent it, plus a
small summary used by the History list. No database: list reads every file.

This is the UI transcript. The agent's own short-term memory stays in
util_services/conversation_memory (sqlite window) and is not touched here.
"""

from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_DIR = _REPO_ROOT / "data_local_storage" / "chat_storage"

_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
_SUMMARY_KEYS = ("session_id", "user_id", "title", "preview", "message_count", "updated_at")
_lock = threading.Lock()


def valid_session_id(session_id: str) -> bool:
    return bool(_SESSION_ID_RE.match(session_id or ""))


def _path(session_id: str) -> Path:
    if not valid_session_id(session_id):
        raise ValueError("Invalid session id.")
    return _DIR / f"{session_id}.json"


def _one_line(text: Any, limit: int = 200) -> str:
    line = " ".join(str(text or "").split())
    return line if len(line) <= limit else line[: limit - 1] + "…"


def _summarize(session_id: str, user_id: Optional[str], snapshot: Dict[str, Any]) -> Dict[str, Any]:
    messages = [m for m in (snapshot.get("messages") or []) if isinstance(m, dict)]
    first_user = next((m for m in messages if m.get("role") == "user"), None)
    last_reply = next(
        (m for m in reversed(messages) if m.get("role") in ("agent", "confirmation")),
        messages[-1] if messages else None,
    )
    updated_at = (messages[-1].get("timestamp") if messages else None) or (
        datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    return {
        "session_id": session_id,
        "user_id": user_id,
        "title": _one_line(first_user.get("content") if first_user else "Conversation", 120),
        "preview": _one_line(last_reply.get("content") if last_reply else ""),
        "message_count": len(messages),
        "updated_at": updated_at,
    }


def _read(path: Path) -> Optional[Dict[str, Any]]:
    try:
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def save(session_id: str, user_id: Optional[str], snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Create or replace the session file. Returns its summary."""
    path = _path(session_id)
    record = _summarize(session_id, user_id, snapshot)
    record["snapshot"] = snapshot
    with _lock:
        _DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False)
        os.replace(tmp, path)
    return {k: record[k] for k in _SUMMARY_KEYS}


def list_sessions(user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Summaries, newest first; only `user_id`'s sessions when given."""
    if not _DIR.exists():
        return []
    rows = []
    for path in _DIR.glob("*.json"):
        record = _read(path)
        if not record:
            continue
        if user_id and record.get("user_id") not in (None, user_id):
            continue
        rows.append({k: record.get(k) for k in _SUMMARY_KEYS})
    rows.sort(key=lambda r: str(r.get("updated_at") or ""), reverse=True)
    return rows


def get(session_id: str) -> Optional[Dict[str, Any]]:
    """Full record (summary + snapshot), or None."""
    path = _path(session_id)
    return _read(path) if path.exists() else None


def delete(session_id: str) -> bool:
    path = _path(session_id)
    with _lock:
        if not path.exists():
            return False
        path.unlink()
        return True
