"""Node: format_for_speech — clean up the LLM response for display."""

from __future__ import annotations

import re

from core.graph.state import VoiceState

# Markdown patterns to strip, ordered from most specific to least
# specific to avoid partial-match issues.
_MD_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"```[\s\S]*?```"), ""),                # code blocks -> remove
    (re.compile(r"\[([^\]]+)\]\([^)]+\)"), r"\1"),    # [text](url) -> text
    (re.compile(r"#{1,6}\s*"), ""),                     # ### heading -> heading
    (re.compile(r"\*\*(.+?)\*\*"), r"\1"),              # **bold** -> bold
    (re.compile(r"\*(.+?)\*"), r"\1"),                  # *italic* -> italic
    (re.compile(r"`([^`]+)`"), r"\1"),                  # `code` -> code
    (re.compile(r"^\s*[-*]\s+", re.MULTILINE), ""),    # bullet lists
    (re.compile(r"^\s*\d+\.\s+", re.MULTILINE), ""),   # numbered lists
]


def format_for_speech(state: VoiceState) -> dict:
    """Strip markdown artifacts and normalise whitespace for clean display."""
    if state.get("messages"):
        text = str(state["messages"][-1].content)
    else:
        text = state.get("response_text", "")
    for pattern, replacement in _MD_PATTERNS:
        text = pattern.sub(replacement, text)
    return {"response_text": " ".join(text.split())}
