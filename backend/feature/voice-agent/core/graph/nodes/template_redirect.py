"""Node: template_redirect - short-circuits the graph with a ui_action.

When the user asks to create a template, this node sets a friendly
response and a ``ui_action`` payload that tells the frontend to open
the Library's Create Template uploader flow.
"""

from __future__ import annotations

import logging

from core.graph.state import VoiceState

logger = logging.getLogger(__name__)


_RESPONSE_TEXT = {
    "english": (
        "Sure! I'll open the template creator for you. "
        "Upload your document there and the system will build a reusable template from it."
    ),
    "simplified_chinese": (
        "好的！我来帮你打开模板创建器。"
        "请在那里上传你的文档，系统会自动生成一个可复用的模板。"
    ),
    "traditional_chinese": (
        "好的！我來幫你打開模板建立器。"
        "請在那裡上傳你的文件，系統會自動產生一個可重複使用的範本。"
    ),
}


async def template_redirect(state: VoiceState) -> dict:
    """Return response_text + ui_action for template-create intent."""
    logger.info("template_redirect: returning ui_action to open Library uploader")

    lang = state.get("detected_language", "english")
    response_text = _RESPONSE_TEXT.get(lang, _RESPONSE_TEXT["english"])

    return {
        "response_text": response_text,
        "ui_action": {
            "type": "navigate",
            "path": "/library",
            "state": {"openCreateTemplate": True},
        },
    }
