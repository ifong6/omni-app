"""Graph assembly - wires nodes and edges into a compiled StateGraph.

Uses lazy initialization so the graph is only compiled on first use,
making it easier to test with different configs or mocked services.
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, StateGraph

from core.graph.nodes import (
    call_orchestrator,
    detect_language,
    format_for_speech,
    intent_router,
    load_memory,
    run_tool,
    save_memory,
    stt,
    template_redirect,
    think,
)
from core.graph.routing import (
    route_after_intent,
    should_continue_turn,
    should_use_tool,
)
from core.graph.state import VoiceState

_graph: Any | None = None


def build_graph():
    """Assemble and compile the voice assistant graph."""
    graph = StateGraph(VoiceState)

    graph.add_node("stt", stt)
    graph.add_node("detect_language", detect_language)
    graph.add_node("intent_router", intent_router)
    graph.add_node("template_redirect_node", template_redirect)
    graph.add_node("call_orchestrator", call_orchestrator)
    graph.add_node("load_memory", load_memory)
    graph.add_node("think", think)
    graph.add_node("run_tool", run_tool)
    graph.add_node("format_for_speech", format_for_speech)
    graph.add_node("save_memory", save_memory)

    graph.set_entry_point("stt")
    graph.add_conditional_edges(
        "stt",
        should_continue_turn,
        {
            "detect_language": "detect_language",
            END: END,
        },
    )
    graph.add_edge("detect_language", "intent_router")
    graph.add_conditional_edges(
        "intent_router",
        route_after_intent,
        {
            "template_redirect_node": "template_redirect_node",
            "call_orchestrator": "call_orchestrator",
            "load_memory": "load_memory",
        },
    )
    graph.add_edge("template_redirect_node", "save_memory")
    graph.add_edge("call_orchestrator", "format_for_speech")
    graph.add_edge("load_memory", "think")
    graph.add_conditional_edges(
        "think",
        should_use_tool,
        {
            "run_tool": "run_tool",
            "format_for_speech": "format_for_speech",
        },
    )
    graph.add_edge("run_tool", "think")
    graph.add_edge("format_for_speech", "save_memory")
    graph.add_edge("save_memory", END)

    return graph.compile()


def get_graph():
    """Return the shared compiled graph, building it on first call."""
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


def set_graph(graph: Any) -> Any:
    """Replace the shared compiled graph explicitly."""
    global _graph
    _graph = graph
    return graph


def reset_graph() -> None:
    """Drop the shared compiled graph so it will be rebuilt on next use."""
    global _graph
    _graph = None
