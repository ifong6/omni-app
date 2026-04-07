"""Node: template_redirect - short-circuits the graph with an in-chat upload action.

When the user asks to create a template, this node sets a friendly
response and a ``ui_action`` payload that asks the user to upload one
document directly in chat.
"""

from __future__ import annotations

import logging

from core.graph.state import VoiceState

logger = logging.getLogger(__name__)


_RESPONSE_TEXT = {
    "english": (
        "Sure. Please attach one document in chat and click confirm. "
        "I will use that file to create your template."
    ),
    "simplified_chinese": (
        "Sure. Please attach one document in chat and click confirm. "
        "I will use that file to create your template."
    ),
    "traditional_chinese": (
        "Sure. Please attach one document in chat and click confirm. "
        "I will use that file to create your template."
    ),
}


async def template_redirect(state: VoiceState) -> dict:
    """Return response_text + ui_action for template-create intent."""
    logger.info("template_redirect: returning in-chat template upload action")

    lang = state.get("detected_language", "english")
    response_text = _RESPONSE_TEXT.get(lang, _RESPONSE_TEXT["english"])

    return {
        "response_text": response_text,
        "ui_action": {"type": "template_upload", "state": {"maxFiles": 1}},
    }
