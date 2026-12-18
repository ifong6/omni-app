"""Shared conversation memory for the orchestrator and the finance agent.

One rolling window per session_id, holding only the real conversation:
the user's messages and the assistant's replies (including clarifying
questions). Both layers read the same window; it is written once per API
request at the API boundary (main_server.py), so nothing is recorded twice.

Window size comes from omni-staged.yaml -> memory.window (default 15). When a
new message would exceed it, the oldest message for that session is dropped.

Storage: backend/conversation_memory.sqlite (next to the LangGraph checkpoint files).
"""

from __future__ import annotations

import sqlite3
import threading
from typing import Dict, List

from shared.constants import BACKEND_DIR
from util_services.prompt_registry import memory_window, trace

_DB_PATH = str(BACKEND_DIR / "conversation_memory.sqlite")
_lock = threading.Lock()
_conn = sqlite3.connect(_DB_PATH, check_same_thread=False)
_conn.execute(
    """
    CREATE TABLE IF NOT EXISTS conversation_messages (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id  TEXT NOT NULL,
        role        TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
        content     TEXT NOT NULL,
        created_at  TEXT NOT NULL DEFAULT (datetime('now'))
    )
    """
)
_conn.execute(
    "CREATE INDEX IF NOT EXISTS idx_conversation_session ON conversation_messages (session_id, id)"
)
_conn.commit()


def get_history(session_id: str) -> List[Dict[str, str]]:
    """The session's window, oldest first: [{"role": "user"|"assistant", "content": ...}]."""
    with _lock:
        rows = _conn.execute(
            "SELECT role, content FROM conversation_messages WHERE session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()
    return [{"role": role, "content": content} for role, content in rows]


def append(session_id: str, role: str, content: str) -> None:
    """Add one message, then drop the oldest ones beyond the window size."""
    content = (content or "").strip()
    if not session_id or not content:
        return
    window = memory_window()
    with _lock:
        _conn.execute(
            "INSERT INTO conversation_messages (session_id, role, content) VALUES (?, ?, ?)",
            (session_id, role, content),
        )
        _conn.execute(
            """
            DELETE FROM conversation_messages
            WHERE session_id = ? AND id NOT IN (
                SELECT id FROM conversation_messages WHERE session_id = ?
                ORDER BY id DESC LIMIT ?
            )
            """,
            (session_id, session_id, window),
        )
        _conn.commit()
        size = _conn.execute(
            "SELECT COUNT(*) FROM conversation_messages WHERE session_id = ?", (session_id,)
        ).fetchone()[0]
    trace("memory", session=session_id, appended=role, size=f"{size}/{window}")


def record_turn(session_id: str, user_message: str, assistant_reply: str | None) -> None:
    """Record one request/response exchange (reply may be None on failure)."""
    append(session_id, "user", user_message)
    if assistant_reply:
        append(session_id, "assistant", assistant_reply)


def clear(session_id: str) -> None:
    with _lock:
        _conn.execute("DELETE FROM conversation_messages WHERE session_id = ?", (session_id,))
        _conn.commit()


def format_history(session_id: str) -> str:
    """Prompt-ready transcript of the window (prior turns only, oldest first)."""
    history = get_history(session_id)
    if not history:
        return "(No previous messages)"
    names = {"user": "User", "assistant": "Assistant"}
    return "\n".join(f"{names[m['role']]}: {m['content']}" for m in history)
