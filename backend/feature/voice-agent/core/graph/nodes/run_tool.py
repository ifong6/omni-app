"""Node: run_tool — execute every tool the LLM requested."""

from __future__ import annotations

from langchain_core.messages import ToolMessage

from core.graph.state import VoiceState
from tools.registry import get_tool_map


def run_tool(state: VoiceState) -> dict:
    """Read ``tool_calls`` from the last AI message, invoke each tool,
    and return ``ToolMessage`` results so the LLM can see the output
    on the next ``think`` pass.
    """
    last_message = state["messages"][-1]
    tool_map = get_tool_map()
    tool_results: list[ToolMessage] = []

    for call in last_message.tool_calls:
        tool_fn = tool_map.get(call["name"])
        if not tool_fn:
            result = f"Tool '{call['name']}' not found."
        else:
            try:
                result = tool_fn.invoke(call["args"])
            except Exception as exc:
                result = f"Tool '{call['name']}' failed: {exc}"

        tool_results.append(
            ToolMessage(content=str(result), tool_call_id=call["id"])
        )

    return {
        "messages": tool_results,
        "tool_loop_count": state["tool_loop_count"] + 1,
    }
