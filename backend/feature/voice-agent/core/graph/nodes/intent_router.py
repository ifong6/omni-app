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
    r"\b(quotation|invoice|receipt|job\s*order|bank\s*statement|ledger|"
    r"revenue|expense\s*report|monthly\s*statement|settlement)\b",
    re.IGNORECASE,
)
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


def _is_template_create_intent(text: str) -> bool:
    """Return True when the user wants to create/generate a template."""
    return bool(_TEMPLATE_KW.search(text) and _TEMPLATE_ACTION.search(text))


def _is_orchestrator_intent(text: str) -> bool:
    """Return True when the transcript looks task-oriented (non-template)."""
    if _FINANCE_KW.search(text) and _FINANCE_ACTION.search(text):
        return True
    if _HR_KW.search(text) and _HR_ACTION.search(text):
        return True
    return False


async def intent_router(state: VoiceState) -> dict:
    """Check transcript for template-redirect or orchestrator intents."""
    text = state["user_input"]

    if _is_template_create_intent(text):
        logger.info("intent_router: template-create intent → redirect to Library")
        return {"template_redirect": True, "orchestrator_route": False}

    should_route = _is_orchestrator_intent(text)
    if should_route:
        logger.info("intent_router: orchestrator intent detected, delegating")
    else:
        logger.debug("intent_router: no orchestrator intent, using voice LLM")

    return {"template_redirect": False, "orchestrator_route": should_route}
