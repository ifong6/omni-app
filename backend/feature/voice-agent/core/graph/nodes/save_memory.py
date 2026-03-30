"""Node: save_memory - persist the turn to conversation history."""

from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage

from core.graph.state import VoiceState
from core.memory import get_memory_store


def save_memory(state: VoiceState) -> dict:
    """Append the user message and assistant response so the next
    turn has conversational context.
    """
    if state.get("skip_turn", False) or not state.get("user_input", "").strip():
        return {}

    store = get_memory_store()
    store.append(
        state["session_id"],
        [
            HumanMessage(content=state["user_input"]),
            AIMessage(content=state["response_text"]),
        ],
    )
    return {}
