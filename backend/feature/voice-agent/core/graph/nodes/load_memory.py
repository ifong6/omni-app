"""Node: load_memory — pull conversation history and build the message list."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from core.graph.state import VoiceState
from core.memory import get_memory_store
from core.prompts import VOICE_ASSISTANT_PROMPT


def load_memory(state: VoiceState) -> dict:
    """Prepend the system prompt and trimmed history before the current
    user message so the LLM has full conversational context.
    """
    store = get_memory_store()
    history = store.get(state["session_id"])

    messages = [
        SystemMessage(content=VOICE_ASSISTANT_PROMPT),
        *history,
        HumanMessage(content=state["user_input"]),
    ]
    return {"messages": messages, "tool_loop_count": 0}
