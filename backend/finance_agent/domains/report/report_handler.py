"""report:query handler — business numbers in chat (read-only).

Question -> ReportSpec (LLM) -> numbers (report_engine, Python) -> 1–2 sentence
answer (LLM, from the numbers only) + an optional report block (table / chart)
that rides the reply to the app, like attached_document does for documents."""

import logging

from finance_agent.services import report_engine
from finance_agent.state.FinanceAgentState import FinanceAgentState
from util_services import language, progress

logger = logging.getLogger(__name__)


def report_handler_node(state: FinanceAgentState):
    session_id = state.get("session_id")
    progress.step(session_id, "node:report_handler")
    question = state.get("user_input") or ""
    index = state.get("index", 0)
    lang = language.reply_language(session_id, question)
    try:
        spec = report_engine.plan_report(question, state.get("conversation_history") or "")
        logger.info("[report] spec: %s", spec.model_dump(exclude_none=True))
        progress.step(session_id, "report.compute", metric=report_engine._label("metrics", spec.metric, lang))
        result = report_engine.compute(spec, lang)
        logger.info("[report] %s %s = %s (n=%s, block=%s)", result["metric"], result["period"],
                    result["value_text"], result["count"], (result.get("block") or {}).get("kind"))
        text = report_engine.answer(question, result, language.instruction(lang))
        return {"index": index + 1,
                "handler_result": {"input": question, "output": text},
                "report": result.get("block")}
    except Exception:
        logger.exception("[report] failed")
        return {"index": index + 1,
                "handler_result": {"input": question,
                                   "output": "Sorry — I couldn't work out that report. Try naming the period, e.g. 本月 or 2025."}}
