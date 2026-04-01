"""Graph state definition.

``VoiceState`` is the typed dict that flows between every node.
This module intentionally contains no shared resources - LLM,
memory, and tools live in their own modules to avoid circular
imports and global mutable state.
"""

from __future__ import annotations

import operator
from typing import Annotated, Literal, Sequence, TypedDict

from langchain_core.messages import BaseMessage

MAX_TOOL_LOOPS = 3
"""Safety cap - prevents infinite tool-call cycles."""


class VoiceState(TypedDict):
    """Data packet that flows between graph nodes for a single voice turn."""

    input_mode: Literal["text", "voice"]
    """Whether the turn came from typed text or microphone capture."""

    user_input: str
    """User text, either typed directly or transcribed from speech."""

    skip_turn: bool
    """Whether the graph should end early without LLM or memory work."""

    detected_language: str
    """Language detected from user input: 'english', 'simplified_chinese', or 'traditional_chinese'."""

    session_id: str
    """Identifies the conversation for memory lookup."""

    user_id: str | None
    """Authenticated user identifier forwarded to the orchestrator when available."""

    messages: Annotated[Sequence[BaseMessage], operator.add]
    """Full message list (system + history + current turn)."""

    response_text: str
    """Final cleaned response text."""

    tool_loop_count: int
    """How many tool loops have been executed (bounded by MAX_TOOL_LOOPS)."""

    orchestrator_route: bool
    """Whether this turn should be delegated to the orchestrator pipeline."""

    template_redirect: bool
    """Whether this turn should short-circuit with a UI redirect to the template creator."""

    attached_files: list[dict]
    """File references from the frontend: [{file_id, filename}]."""

    template_data: dict | None
    """Structured template payload from orchestrator (for frontend side panel)."""

    ui_action: dict | None
    """Navigation action for the frontend (e.g. open Library's create-template flow)."""

    voice_confirm: bool
    """Whether user said yes/confirm in response to a pending confirmation."""

    voice_cancel: bool
    """Whether user said no/cancel in response to a pending confirmation."""
