"""Node: template_redirect - short-circuits the graph with a ui_action.

When the user asks to create a template, this node sets a friendly
response and a ``ui_action`` payload that tells the frontend to open
the Library's Create Template uploader flow.
"""

from __future__ import annotations

import logging

from core.graph.state import VoiceState

logger = logging.getLogger(__name__)


async def template_redirect(state: VoiceState) -> dict:
    """Return response_text + ui_action for template-create intent."""
    logger.info("template_redirect: returning ui_action to open Library uploader")

    return {
        "response_text": (
            "Sure! I'll open the template creator for you. "
            "Upload your document there and the system will build a reusable template from it."
        ),
        "ui_action": {
            "type": "navigate",
            "path": "/library",
            "state": {"openCreateTemplate": True},
        },
    }
