"""Conditional edge logic - controls graph flow after graph nodes."""

from __future__ import annotations

from langgraph.graph import END

from core.graph.state import MAX_TOOL_LOOPS, VoiceState


def should_continue_turn(state: VoiceState) -> str:
    """Route blank turns straight to ``END`` after the STT step."""
    if state["skip_turn"] or not state["user_input"].strip():
        return END
    return "detect_language"


def route_after_intent(state: VoiceState) -> str:
    """Route template-create to redirect, other tasks to orchestrator, else local LLM."""
    if state.get("template_redirect"):
        return "template_redirect_node"
    if state.get("orchestrator_route"):
        return "call_orchestrator"
    return "load_memory"


def should_use_tool(state: VoiceState) -> str:
    """Route to ``run_tool`` or ``format_for_speech``.

    Returns ``"run_tool"`` when the LLM requested tool calls and we
    have not hit the safety cap, otherwise ``"format_for_speech"``.
    """
    last = state["messages"][-1]
    if state["tool_loop_count"] >= MAX_TOOL_LOOPS:
        return "format_for_speech"
    if hasattr(last, "tool_calls") and last.tool_calls:
        return "run_tool"
    return "format_for_speech"
