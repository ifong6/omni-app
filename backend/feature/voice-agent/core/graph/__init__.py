"""Voice Assistant Graph - LangGraph pipeline for processing turns.

Pipeline flow::

    START
      |
      v
    stt ------------ validate pre-transcribed text input
      |
      v
    should_continue_turn?  (conditional edge)
      |          |
      | no       | yes
      |          v
      |        detect_language --- classify input as en/zh-CN/zh-TW
      |          |
      |          v
      |        intent_router --- keyword check for task intents (EN + ZH)
      |          |
      |          v
      |        route_after_intent?  (conditional edge)
      |          |          |               |
      |          |          | template      | orchestrator
      |          | local    v               v
      |          |    template_redirect_node   call_orchestrator
      |          |        |                 |
      |          v        |                 v
      |        load_memory|           format_for_speech
      |          |        |                 |
      |          v        |                 |
      |        think      |                 |
      |          |        |                 |
      |          v        |                 |
      |        should_use_tool?             |
      |          |          |               |
      |          | no       | yes           |
      |          |          v               |
      |          |        run_tool          |
      |          |          |               |
      |          |          v               |
      |          |        think             |
      |          v          v               v
      |        format_for_speech            |
      |          |                          |
      |          v                          |
      |        save_memory <----------------+
      |          |
      v          v
    END        END

Submodules:
    state    - VoiceState definition
    nodes/   - one file per graph node (stt, detect_language, load_memory, think, ...)
    routing  - conditional edge logic
    builder  - graph assembly and compiled graph
"""

from __future__ import annotations

from core.graph.builder import get_graph
from core.memory import get_memory_store


def _initial_state(
    *,
    user_input: str,
    session_id: str,
    user_id: str | None = None,
    attached_files: list[dict] | None = None,
) -> dict:
    """Build the seed state dict passed to ``graph.ainvoke``."""
    return {
        "input_mode": "text",
        "user_input": user_input,
        "skip_turn": False,
        "detected_language": "english",
        "session_id": session_id,
        "user_id": user_id,
        "messages": [],
        "response_text": "",
        "tool_loop_count": 0,
        "orchestrator_route": False,
        "template_redirect": False,
        "attached_files": attached_files or [],
        "template_data": None,
        "ui_action": None,
    }


async def run_turn(
    user_input: str,
    *,
    session_id: str = "default",
    user_id: str | None = None,
    attached_files: list[dict] | None = None,
) -> dict:
    """Process one turn with pre-transcribed text.

    Returns:
        Dict with response_text and optional template_data.
    """
    graph = get_graph()
    result = await graph.ainvoke(
        _initial_state(
            user_input=user_input,
            session_id=session_id,
            user_id=user_id,
            attached_files=attached_files,
        ),
    )
    return {
        "response_text": result["response_text"],
        "template_data": result.get("template_data"),
        "ui_action": result.get("ui_action"),
    }


def clear_session(session_id: str) -> None:
    """Wipe conversation memory for *session_id*."""
    store = get_memory_store()
    store.clear(session_id)
