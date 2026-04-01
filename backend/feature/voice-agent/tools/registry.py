"""Tool registry — single source of truth for all tool access.

Every module that needs tools should import through this registry
rather than importing ``ALL_TOOLS`` directly from ``example_tools``.
"""

from __future__ import annotations

from tools.example_tools import ALL_TOOLS


def get_tools(enable_tools: bool = True) -> list:
    """Return the active tool list.

    Pass ``enable_tools=False`` to run as a simple chain with no
    agent overhead (~200-500 ms saved per tool call).
    """
    if not enable_tools:
        return []
    return list(ALL_TOOLS)


def get_tool_map() -> dict[str, object]:
    """Return a name -> tool lookup table for executing tool calls."""
    return {t.name: t for t in ALL_TOOLS}
