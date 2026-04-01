"""Node: think — invoke the LLM with the current message list."""

from __future__ import annotations

import logging

from langchain_core.messages import AIMessage

from core.graph.state import VoiceState
from core.llm import get_llm_with_tools

logger = logging.getLogger(__name__)


def _build_fallback_message(exc: Exception) -> str:
    """Return a short spoken fallback without hiding actionable config errors."""
    if isinstance(exc, ValueError):
        return str(exc)
    return f"I'm having trouble processing that right now. ({type(exc).__name__})"


async def think(state: VoiceState) -> dict:
    """Call the LLM, which may respond with plain text *or* tool-call requests.

    The router (``should_use_tool``) inspects the response to decide
    which path the graph takes next.
    """
    try:
        llm = get_llm_with_tools()
        ai_message = await llm.ainvoke(list(state["messages"]))
    except Exception as exc:
        logger.exception("Voice-agent think node failed")
        ai_message = AIMessage(content=_build_fallback_message(exc))
    return {"messages": [ai_message]}
