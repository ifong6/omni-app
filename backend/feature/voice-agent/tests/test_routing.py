"""Tests for graph routing helpers."""

from __future__ import annotations

from types import SimpleNamespace

from langgraph.graph import END

from core.graph.routing import (
    route_after_intent,
    should_continue_turn,
    should_use_tool,
)
from core.graph.state import MAX_TOOL_LOOPS


def test_should_continue_turn_ends_when_turn_is_skipped():
    """skip_turn should short-circuit directly to END."""
    state = {"skip_turn": True, "user_input": "Hello"}

    assert should_continue_turn(state) == END


def test_should_continue_turn_ends_on_blank_input():
    """Blank user_input should end before memory loading."""
    state = {"skip_turn": False, "user_input": "   "}

    assert should_continue_turn(state) == END


def test_should_continue_turn_loads_memory_for_real_input():
    """Non-empty user_input should continue into the main graph."""
    state = {"skip_turn": False, "user_input": "Hello"}

    assert should_continue_turn(state) == "detect_language"


def test_route_after_intent_template_redirect():
    """Template-create intent should redirect to template_redirect node."""
    state = {"template_redirect": True, "orchestrator_route": False}

    assert route_after_intent(state) == "template_redirect_node"


def test_route_after_intent_orchestrator():
    """Task-like turns should branch into the orchestrator node."""
    state = {"template_redirect": False, "orchestrator_route": True}

    assert route_after_intent(state) == "call_orchestrator"


def test_route_after_intent_local_llm():
    """Normal conversational turns should stay on the voice LLM path."""
    state = {"template_redirect": False, "orchestrator_route": False}

    assert route_after_intent(state) == "load_memory"


def test_should_use_tool_routes_to_run_tool():
    """A message with tool calls should route to run_tool under the cap."""
    state = {
        "messages": [SimpleNamespace(tool_calls=[{"id": "call-1", "name": "calc", "args": {}}])],
        "tool_loop_count": 0,
    }

    assert should_use_tool(state) == "run_tool"


def test_should_use_tool_routes_to_format_when_cap_reached():
    """The safety cap should force the graph back to response formatting."""
    state = {
        "messages": [SimpleNamespace(tool_calls=[{"id": "call-1", "name": "calc", "args": {}}])],
        "tool_loop_count": MAX_TOOL_LOOPS,
    }

    assert should_use_tool(state) == "format_for_speech"
