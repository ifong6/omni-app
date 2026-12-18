"""Live progress steps for the streaming chat routes.

A streaming request opens a channel for its session_id; while the graph runs,
nodes and agent tool calls report events (``node:<name>``, ``tool:<name>``,
``finance.intent``). Each event is turned into a user-facing label from
omni-staged.yaml (`progress` + each workflow's `steps`) and queued for the
SSE response. With no open channel (the plain JSON routes) reporting is a no-op.

Keyed by session_id rather than thread/context because the orchestrator runs
the finance agent on a worker thread.
"""

from __future__ import annotations

import queue
import threading
from typing import Dict, List, Optional

from util_services.prompt_registry import first_step_label, step_display, step_label, trace

_lock = threading.Lock()
_channels: Dict[str, "queue.Queue[dict]"] = {}
_workflows: Dict[str, List[str]] = {}
_last_label: Dict[str, str] = {}


def open_channel(session_id: str) -> "queue.Queue[dict]":
    """Start collecting steps for this session; queues the first step at once."""
    q: "queue.Queue[dict]" = queue.Queue()
    with _lock:
        _channels[session_id] = q
        _workflows.pop(session_id, None)
        _last_label.pop(session_id, None)
    _put(session_id, "start", first_step_label())
    return q


def close_channel(session_id: str) -> None:
    with _lock:
        _channels.pop(session_id, None)
        _workflows.pop(session_id, None)
        _last_label.pop(session_id, None)


def set_workflows(session_id: Optional[str], workflow_ids: List[str]) -> None:
    """Remember which finance workflow(s) this request runs, for step labels."""
    if not session_id:
        return
    with _lock:
        if session_id in _channels:
            _workflows[session_id] = list(workflow_ids)


def step(session_id: Optional[str], event: str, **details: object) -> None:
    """Report that `event` happened; shown only if the YAML gives it a label.
    `details` fill the label's {placeholders} (e.g. "Searching for {terms}")."""
    if not session_id:
        return
    with _lock:
        if session_id not in _channels:
            return
        workflows = _workflows.get(session_id, [])
    label = step_label(event, workflows)
    if label and details:
        try:
            label = label.format(**details)
        except (KeyError, IndexError, ValueError):
            pass
    if label:
        _put(session_id, event, label)


def _put(session_id: str, event: str, label: str) -> None:
    # kind / icon / display text come from omni-staged.yaml `step_types`.
    shown = step_display(event, label)
    with _lock:
        q = _channels.get(session_id)
        if q is None or _last_label.get(session_id) == shown["label"]:
            return
        _last_label[session_id] = shown["label"]
    q.put({"type": "step", "event": event, **shown})
    trace("step", session=session_id, event=event, kind=shown["kind"], label=shown["label"])
