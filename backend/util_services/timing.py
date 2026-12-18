"""Per-request timing for the agent workflow (omni-staged.yaml `debug.timing`).

One request = one Timeline (a ContextVar, so it follows the request into
LangGraph's node threads and into LLM calls). It records:
  - every LangGraph node        (wrapped in core/graph + finance_agent/graph builders)
  - every LLM call               (LangChain callback on llm_wrapper.get_llm)
  - every tool call              (same callback, e.g. the job/quotation ReAct agents)
and prints one summary when the request finishes:

  [timing] session=… total=9.84s  llm=7.91s in 5 calls  tools=0.02s
     0.00s  +2.31s  core.intent_analyzer
     0.01s    llm 2.30s  intent_analyzer  gpt-5-mini  in=2,914 out=118
     2.31s  +0.95s  core.agent_classifier
     ...

The left column is when the step started (seconds since the request began);
`+N` is how long it took. Nested lines are the LLM / tool calls inside it.
"""

from __future__ import annotations

import functools
import threading
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler


@dataclass
class _Event:
    kind: str            # "node" | "llm" | "tool"
    name: str
    start: float         # seconds since the request began
    duration: float
    depth: int
    detail: str = ""


@dataclass
class Timeline:
    session_id: str
    label: str
    t0: float = field(default_factory=time.perf_counter)
    events: List[_Event] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, event: _Event) -> None:
        with self.lock:
            self.events.append(event)


_timeline: ContextVar[Optional[Timeline]] = ContextVar("omni_timeline", default=None)
_node: ContextVar[Optional[str]] = ContextVar("omni_timing_node", default=None)
_depth: ContextVar[int] = ContextVar("omni_timing_depth", default=0)


def enabled() -> bool:
    try:
        from util_services.prompt_registry import load_config
        return bool(load_config().debug.timing)
    except Exception:
        return False


# --------------------------------------------------------------------------
# Request scope
# --------------------------------------------------------------------------

def run_timed(session_id: str, label: str, fn: Callable[[], Any]) -> Any:
    """Run one API request under a fresh Timeline and print its summary."""
    if not enabled():
        return fn()
    timeline = Timeline(session_id=session_id, label=label)
    token = _timeline.set(timeline)
    try:
        return fn()
    finally:
        _timeline.reset(token)
        print(_summary(timeline), flush=True)


def _now(timeline: Timeline) -> float:
    return time.perf_counter() - timeline.t0


def carry(fn: Callable) -> Callable:
    """Run `fn` in another thread inside this request's timing scope. Carries
    only the timing ContextVars (not LangGraph's), so nested graphs behave as before."""
    timeline, node, depth = _timeline.get(), _node.get(), _depth.get()

    @functools.wraps(fn)
    def run(*args, **kwargs):
        tokens = (_timeline.set(timeline), _node.set(node), _depth.set(depth))
        try:
            return fn(*args, **kwargs)
        finally:
            _depth.reset(tokens[2]); _node.reset(tokens[1]); _timeline.reset(tokens[0])

    return run


# --------------------------------------------------------------------------
# Graph nodes
# --------------------------------------------------------------------------

def timed_node(graph: str, name: str, fn: Callable) -> Callable:
    """Wrap a LangGraph node so its run time is recorded (signature preserved)."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        timeline = _timeline.get()
        if timeline is None:
            return fn(*args, **kwargs)
        depth = _depth.get()
        node_token = _node.set(f"{graph}.{name}")
        depth_token = _depth.set(depth + 1)
        start = _now(timeline)
        outcome = ""
        try:
            return fn(*args, **kwargs)
        except BaseException as exc:  # interrupts (GraphInterrupt) pass through here too
            outcome = "interrupt" if type(exc).__name__ == "GraphInterrupt" else f"error: {type(exc).__name__}"
            raise
        finally:
            _node.reset(node_token)
            _depth.reset(depth_token)
            timeline.add(_Event("node", f"{graph}.{name}", start, _now(timeline) - start, depth, outcome))

    return wrapper


# --------------------------------------------------------------------------
# LLM + tool calls (LangChain callback)
# --------------------------------------------------------------------------

class TimingCallback(BaseCallbackHandler):
    """Records every chat-model / tool run into the current request's Timeline."""

    def __init__(self) -> None:
        self._open: Dict[UUID, tuple] = {}
        self._lock = threading.Lock()

    def _begin(self, run_id: UUID, kind: str, name: str) -> None:
        timeline = _timeline.get()
        if timeline is None:
            return
        with self._lock:
            self._open[run_id] = (timeline, kind, name, _now(timeline), _depth.get(), _node.get())

    def _end(self, run_id: UUID, detail: str = "") -> None:
        with self._lock:
            opened = self._open.pop(run_id, None)
        if not opened:
            return
        timeline, kind, name, start, depth, node = opened
        where = (node or "").split(".", 1)[-1]
        timeline.add(_Event(kind, name, start, _now(timeline) - start, depth,
                            f"{where}  {detail}".strip()))

    # Chat models fire on_chat_model_start; completion models on_llm_start.
    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self._begin(run_id, "llm", _model_name(serialized, kwargs))

    def on_llm_start(self, serialized, prompts, *, run_id, **kwargs):
        self._begin(run_id, "llm", _model_name(serialized, kwargs))

    def on_llm_end(self, response, *, run_id, **kwargs):
        self._end(run_id, _token_detail(response))

    def on_llm_error(self, error, *, run_id, **kwargs):
        self._end(run_id, f"error: {type(error).__name__}")

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        self._begin(run_id, "tool", (serialized or {}).get("name") or kwargs.get("name") or "tool")

    def on_tool_end(self, output, *, run_id, **kwargs):
        self._end(run_id)

    def on_tool_error(self, error, *, run_id, **kwargs):
        self._end(run_id, f"error: {type(error).__name__}")


CALLBACK = TimingCallback()


def _model_name(serialized: Optional[dict], kwargs: dict) -> str:
    params = kwargs.get("invocation_params") or {}
    name = params.get("model") or params.get("model_name")
    if not name and serialized:
        name = (serialized.get("kwargs") or {}).get("model_name") or (serialized.get("kwargs") or {}).get("model")
    return str(name or "llm").split("/")[-1]


def _token_detail(response: Any) -> str:
    usage = {}
    try:
        usage = (response.llm_output or {}).get("token_usage") or {}
        if not usage and response.generations:
            msg = getattr(response.generations[0][0], "message", None)
            meta = getattr(msg, "usage_metadata", None) or {}
            usage = {"prompt_tokens": meta.get("input_tokens"), "completion_tokens": meta.get("output_tokens")}
    except Exception:
        pass
    p, c = usage.get("prompt_tokens"), usage.get("completion_tokens")
    return f"in={p:,} out={c:,}" if isinstance(p, int) and isinstance(c, int) else ""


# --------------------------------------------------------------------------
# Summary
# --------------------------------------------------------------------------

def _summary(timeline: Timeline) -> str:
    total = _now(timeline)
    with timeline.lock:
        events = sorted(timeline.events, key=lambda e: (e.start, e.depth))
    llm = [e for e in events if e.kind == "llm"]
    tools = [e for e in events if e.kind == "tool"]
    lines = [
        f"[timing] {timeline.label} session={timeline.session_id} total={total:.2f}s  "
        f"llm={sum(e.duration for e in llm):.2f}s in {len(llm)} calls  "
        f"tools={sum(e.duration for e in tools):.2f}s in {len(tools)} calls"
    ]
    for e in events:
        indent = "  " * e.depth
        if e.kind == "node":
            extra = f"  ({e.detail})" if e.detail else ""
            lines.append(f"  {e.start:6.2f}s  {indent}+{e.duration:.2f}s  {e.name}{extra}")
        else:
            lines.append(f"  {e.start:6.2f}s  {indent}  {e.kind} {e.duration:.2f}s  {e.name}  {e.detail}".rstrip())
    return "\n".join(lines)
