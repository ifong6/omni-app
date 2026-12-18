"""Node: intent_router - keyword-based check to decide orchestrator delegation.

Runs after STT, before loading memory. If the user's transcript matches
a task-oriented intent (template, finance, HR), the graph routes to the
main orchestrator instead of the voice assistant LLM path.
"""

from __future__ import annotations

import logging
import re

from core.graph.state import VoiceState

logger = logging.getLogger(__name__)

_TEMPLATE_KW = re.compile(r"\btemplate\b", re.IGNORECASE)
_TEMPLATE_ACTION = re.compile(
    r"\b(create|generate|make|build|parse|produce)\b",
    re.IGNORECASE,
)

_FINANCE_KW = re.compile(
    r"\b(quotation|invoice|receipt|job\s*order|bank\s*statement|"
    r"ledger|revenue|expense\s*report|monthly\s*statement|settlement)\b",
    re.IGNORECASE,
)

# "job" as a standalone token. Uses Latin-letter-only boundaries (not \b)
# so it still matches when glued directly to a CJK character, e.g. the
# mixed-language "...新的job" — Python treats CJK as word chars, so \b
# would find no boundary there.
_JOB_KW = re.compile(r"(?<![a-zA-Z])job(?![a-zA-Z])", re.IGNORECASE)
_FINANCE_ACTION = re.compile(
    r"\b(create|generate|make|process|prepare|file|submit|reconcile|query)\b",
    re.IGNORECASE,
)

_HR_KW = re.compile(
    r"\b(payroll|salary|employee|attendance|leave|overtime|"
    r"recruitment|appraisal|evaluation|training)\b",
    re.IGNORECASE,
)
_HR_ACTION = re.compile(
    r"\b(create|process|submit|update|manage|add|query|check|calculate)\b",
    re.IGNORECASE,
)

# -- Chinese keyword patterns (Simplified + Traditional) ------------------

_TEMPLATE_KW_ZH = re.compile(r"模板|范本|範本")
_TEMPLATE_ACTION_ZH = re.compile(r"创建|創建|生成|制作|製作|建立|做")

_FINANCE_KW_ZH = re.compile(
    r"报价单|報價單|发票|發票|收据|收據|工单|工單|工程|"
    r"银行对账单|銀行對賬單|账本|賬本|收入|支出报告|支出報告|"
    r"月结单|月結單|结算|結算"
)
_FINANCE_ACTION_ZH = re.compile(
    r"创建|創建|生成|制作|製作|处理|處理|准备|準備|提交|对账|對賬|查询|查詢"
)

_HR_KW_ZH = re.compile(
    r"工资|工資|薪资|薪資|员工|員工|考勤|请假|請假|加班|"
    r"招聘|评估|評估|培训|培訓"
)
_HR_ACTION_ZH = re.compile(
    r"创建|創建|处理|處理|提交|更新|管理|添加|查询|查詢|检查|檢查|计算|計算"
)

# -- Voice confirm/cancel patterns --
_CONFIRM_EN = re.compile(
    r"^\s*(yes|yeah|yep|confirm|sure|go ahead|do it|proceed|ok|okay)\s*$",
    re.IGNORECASE,
)
_CANCEL_EN = re.compile(
    r"^\s*(no|nope|cancel|stop|don't|never\s*mind|forget it)\s*$",
    re.IGNORECASE,
)
_CONFIRM_ZH = re.compile(r"确认|確認|好的|是的|可以|没问题|沒問題|同意|继续|繼續")
_CANCEL_ZH = re.compile(r"取消|不要|不用|算了|停止")


def _is_template_create_intent(text: str) -> bool:
    """Return True when the user wants to create/generate a template."""
    if _TEMPLATE_KW.search(text) and _TEMPLATE_ACTION.search(text):
        return True
    if _TEMPLATE_KW_ZH.search(text) and _TEMPLATE_ACTION_ZH.search(text):
        return True
    return False


def _is_orchestrator_intent(text: str) -> bool:
    """Return True when the transcript looks task-oriented (non-template).

    Keyword and action are matched language-agnostically so mixed-language
    phrasing works too (e.g. the English loanword "job" paired with the
    Chinese action "創建").
    """
    has_keyword = bool(
        _FINANCE_KW.search(text)
        or _JOB_KW.search(text)
        or _FINANCE_KW_ZH.search(text)
        or _HR_KW.search(text)
        or _HR_KW_ZH.search(text)
    )
    has_action = bool(
        _FINANCE_ACTION.search(text)
        or _FINANCE_ACTION_ZH.search(text)
        or _HR_ACTION.search(text)
        or _HR_ACTION_ZH.search(text)
    )
    return has_keyword and has_action


async def intent_router(state: VoiceState) -> dict:
    """Check transcript for confirm/cancel, template-redirect, or orchestrator intents."""
    text = state["user_input"]

    # Voice confirm/cancel (short utterances during pending confirmation)
    if _CONFIRM_EN.search(text) or _CONFIRM_ZH.search(text):
        logger.info("intent_router: voice confirm detected")
        return {"voice_confirm": True, "voice_cancel": False,
                "template_redirect": False, "orchestrator_route": False}

    if _CANCEL_EN.search(text) or _CANCEL_ZH.search(text):
        logger.info("intent_router: voice cancel detected")
        return {"voice_cancel": True, "voice_confirm": False,
                "template_redirect": False, "orchestrator_route": False}

    if _is_template_create_intent(text):
        logger.info("intent_router: template-create intent → redirect to Library")
        return {"template_redirect": True, "orchestrator_route": False,
                "voice_confirm": False, "voice_cancel": False}

    should_route = _is_orchestrator_intent(text)
    if should_route:
        logger.info("intent_router: orchestrator intent detected, delegating")
    else:
        logger.debug("intent_router: no orchestrator intent, using voice LLM")

    return {"template_redirect": False, "orchestrator_route": should_route,
            "voice_confirm": False, "voice_cancel": False}
