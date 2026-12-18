"""Numbered list + "pick by number" support for the chat.

When a reply lists records (e.g. the job list from `job:query`), the list is
remembered per session so the user can tap an action chip (omni-staged.yaml
`workflows[].actions`) and then just type `1`, `1,3`, `1-3` or `all`. The
chosen items run one after another (a queue), each as its own finance flow.

In-memory on purpose (small, per session, rebuilt by the next list). After a
server restart the conversation history still lets the LLM resolve "job 1".
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Dict, List, Optional

_lock = threading.Lock()
_listed: Dict[str, dict] = {}        # session -> {"workflow": str, "items": [dict]}
_fresh: Dict[str, str] = {}          # session -> workflow listed during THIS request
_queues: Dict[str, List["QueuedRun"]] = {}
_current: Dict[str, "QueuedRun"] = {}   # run paused on a question (resumed later)


@dataclass
class QueuedRun:
    intent: str
    item: dict
    position: int    # 1-based position in the user's selection
    total: int


# --------------------------------------------------------------------------
# Listed items
# --------------------------------------------------------------------------

def save_listed(session_id: Optional[str], workflow: str, items: List[dict]) -> None:
    if not session_id:
        return
    with _lock:
        _listed[session_id] = {"workflow": workflow, "items": list(items)}
        _fresh[session_id] = workflow


def get_listed(session_id: str) -> Optional[dict]:
    with _lock:
        return _listed.get(session_id)


def pop_fresh(session_id: str) -> Optional[str]:
    """Workflow whose list was produced during the current request (once)."""
    with _lock:
        return _fresh.pop(session_id, None)


# --------------------------------------------------------------------------
# Selection parsing: "1", "1,3", "1 and 3", "1-3", "all"
# --------------------------------------------------------------------------

_ALL = {"all", "all of them", "everything", "every one", "全部", "所有", "全選", "全选"}
_SELECTION_CHARS = re.compile(r"^[\d\s,，、;&\-–~to and]+$", re.IGNORECASE)


def parse_selection(text: str, count: int) -> Optional[List[int]]:
    """1-based indexes the user picked, or None if `text` isn't a pure selection."""
    t = (text or "").strip().lower().rstrip(".!")
    t = re.sub(r"^(job|jobs|no\.?|number|#)\s*", "", t)
    if not t or count <= 0:
        return None
    if t in _ALL:
        return list(range(1, count + 1))
    if not _SELECTION_CHARS.match(t) or not re.search(r"\d", t):
        return None
    picked: List[int] = []
    for a, b in re.findall(r"(\d+)\s*(?:[-–~]|to)\s*(\d+)", t):
        lo, hi = sorted((int(a), int(b)))
        picked.extend(range(lo, hi + 1))
    t = re.sub(r"\d+\s*(?:[-–~]|to)\s*\d+", " ", t)
    picked.extend(int(n) for n in re.findall(r"\d+", t))
    seen: List[int] = []
    for n in picked:
        if 1 <= n <= count and n not in seen:
            seen.append(n)
    return seen or None


# --------------------------------------------------------------------------
# Run queue
# --------------------------------------------------------------------------

def set_queue(session_id: str, runs: List[QueuedRun]) -> None:
    with _lock:
        _queues[session_id] = list(runs)


def next_run(session_id: str) -> Optional[QueuedRun]:
    with _lock:
        q = _queues.get(session_id)
        if not q:
            _queues.pop(session_id, None)
            return None
        return q.pop(0)


def clear_queue(session_id: str) -> None:
    with _lock:
        _queues.pop(session_id, None)
        _current.pop(session_id, None)


def set_current(session_id: str, run: Optional[QueuedRun]) -> None:
    with _lock:
        if run is None:
            _current.pop(session_id, None)
        else:
            _current[session_id] = run


def pop_current(session_id: str) -> Optional[QueuedRun]:
    with _lock:
        return _current.pop(session_id, None)
