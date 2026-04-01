"""Node: stt - pass through pre-transcribed text input.

The web API transcribes audio before invoking the graph, so this node
simply validates the text input and decides whether the turn should
be skipped (empty input).
"""

from __future__ import annotations

import logging

from core.graph.state import VoiceState

logger = logging.getLogger(__name__)


async def stt(state: VoiceState) -> dict:
    """Pass through pre-transcribed user input.

    * If ``state["user_input"]`` has text, continue the turn.
    * If blank, mark the turn as skippable so it ends early.
    """
    user_input = state["user_input"].strip()

    if user_input:
        logger.debug("user_input set, continuing turn")
        return {"user_input": user_input, "skip_turn": False}

    logger.debug("blank input, skipping turn")
    return {"user_input": "", "skip_turn": True}
