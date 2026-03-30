"""Node: load_memory — pull conversation history and build the message list."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Callable

from langchain_core.messages import HumanMessage, SystemMessage

from core.graph.state import VoiceState
from core.memory import get_memory_store
from core.prompts import VOICE_ASSISTANT_PROMPT

# ---------------------------------------------------------------------------
# Lazy loader for the main backend's ``get_language_instruction`` function.
#
# The voice-agent has its own ``core`` package, so a normal
# ``from core.services.language import …`` would resolve to the wrong
# package.  We use ``importlib`` to load by file path *on first call*
# (not at module-import time) so that:
#   1. The name-collision is avoided.
#   2. Tests can run without needing the main backend's transitive deps.
# ---------------------------------------------------------------------------
_LANGUAGE_MODULE_PATH = (
    Path(__file__).resolve().parents[5] / "core" / "services" / "language.py"
)

_get_language_instruction: Callable[[str], str] | None = None


def _load_get_language_instruction() -> Callable[[str], str]:
    """Import ``get_language_instruction`` from the main backend on first use."""
    global _get_language_instruction  # noqa: PLW0603
    if _get_language_instruction is None:
        # Ensure the main backend root is on sys.path so transitive
        # imports inside language.py (e.g. util_services) resolve.
        backend_root = str(_LANGUAGE_MODULE_PATH.parents[2])
        if backend_root not in sys.path:
            sys.path.insert(0, backend_root)

        spec = importlib.util.spec_from_file_location(
            "backend_core_services_language", _LANGUAGE_MODULE_PATH
        )
        mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        _get_language_instruction = mod.get_language_instruction
    return _get_language_instruction


def load_memory(state: VoiceState) -> dict:
    """Prepend the system prompt and trimmed history before the current
    user message so the LLM has full conversational context.

    The system prompt is augmented with a language instruction so the LLM
    responds in the same language as the user's input.
    """
    store = get_memory_store()
    history = store.get(state["session_id"])

    get_instruction = _load_get_language_instruction()
    language_instruction = get_instruction(state["user_input"])

    messages = [
        SystemMessage(content=f"{VOICE_ASSISTANT_PROMPT}\n\n{language_instruction}"),
        *history,
        HumanMessage(content=state["user_input"]),
    ]
    return {"messages": messages, "tool_loop_count": 0}
