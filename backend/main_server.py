from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv


def _load_env_files() -> None:
    """Load repo and backend env files without overriding shell values."""
    backend_dir = Path(__file__).resolve().parent
    repo_root = backend_dir.parent

    load_dotenv(repo_root / ".env", override=False)
    load_dotenv(repo_root / ".env.local", override=False)
    load_dotenv(backend_dir / ".env", override=False)
    load_dotenv(backend_dir / ".env.local", override=True)


_load_env_files()

import re

import uvicorn
from fastapi import APIRouter, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from core.graph.agent_orchestrator_builder import agent_orchestrator, resume_agent_orchestrator
from core.nodes.orchestrator_agent import forget_paused as forget_paused_worker
from core.utils.exceptions import InterruptException
from util_services import conversation_memory, language, selection, progress, speech_to_text, timing
from util_services.prompt_registry import trace, workflow_actions
import asyncio
import json
import threading
from fastapi.responses import StreamingResponse
from core.api_contract.request_models import UserRequest, HumanFeedbackRequest, FinanceDirectRequest, QuickActionItem, QuickActionsResponse
from storage.tinydb_quick_action_store import quick_action_db
from storage import chat_session_store
from finance_agent.graph.finance_agent_flow import finance_agent_flow, resume_agent
from api.services.dashboard_service import (
    delete_dashboard_job,
    delete_dashboard_quotation,
    get_dashboard_jobs,
    get_dashboard_quotations,
    get_home_summary,
    get_job_detail,
    render_quotation_document,
)
from api.services.quotation_status_service import set_quotation_status
from api.services.quotation_document_service import edit_quotation, sign_quotation
from api.controllers.job_controller import router as job_router
try:
    from feature.reconcile_engine.core.reconcile_api import reconciliation_dashboard_router
except ImportError as _e:
    print(f"[WARN] reconcile_engine not available: {_e}")
    reconciliation_dashboard_router = None
try:
    from feature.reconcile_engine.core.statement_upload_api import statement_upload_router
except ImportError as _e:
    print(f"[WARN] statement_upload_api not available: {_e}")
    statement_upload_router = None

# Create FastAPI app
app = FastAPI(title="Main Flow", version="1.0.0")
router = APIRouter(prefix="/agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def extract_response(response):
    """
    Extract status and message from the flow result.
    Returns: (status, message)

    Normalizes displayable statuses (unclear, greeting, empty) to "success"
    so the frontend can handle them uniformly.
    """
    if response is None:
        return "fail", "Internal error: No response generated."

    if isinstance(response, str):
        return "success", response

    if isinstance(response, dict):
        # Aggregation agent returns {"status": "...", "messages": "..."};
        # worker flows return {"status": "...", "result": "<message string>"}
        raw_status = response.get("status", "success")
        message = response.get("messages") or response.get("message") or response.get("final_response")
        if not message and isinstance(response.get("result"), str):
            message = response.get("result")

        # Normalize displayable statuses to "success"
        # Only keep "fail" and "error" as non-success statuses
        if raw_status in ("fail", "error"):
            status = "fail"
        else:
            status = "success"

        if message:
            return status, message

    # Fallback
    return "success", str(response) if response else "No response"


def _with_attached_document(api_response: dict, flow_result) -> dict:
    """Carry a rendered document ({id, name, doc_type, jsx_code, data}) from a
    worker flow result to the top-level API response, where the chat frontend
    reads it (chatSlice → DocumentCard preview)."""
    if isinstance(flow_result, dict) and flow_result.get("attached_document"):
        api_response["attached_document"] = flow_result["attached_document"]
    if isinstance(flow_result, dict) and flow_result.get("report"):
        api_response["report"] = flow_result["report"]   # report:query table / chart
    return api_response


_TEMPLATE_KW = re.compile(r"\btemplate\b", re.IGNORECASE)
_TEMPLATE_ACTION = re.compile(
    r"\b(create|generate|make|build|parse|produce)\b", re.IGNORECASE,
)


def _is_template_create_intent(text: str) -> bool:
    return bool(_TEMPLATE_KW.search(text) and _TEMPLATE_ACTION.search(text))


# ---------------------------------------------------------------------------
# Shared conversation memory: every agent route records its exchange here, once,
# AFTER the flow ran (so flows see only prior turns). See util_services/conversation_memory.py.
# ---------------------------------------------------------------------------
def _reply_text(value) -> str | None:
    """Best-effort plain text of an API reply / interrupt payload."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = [t for t in (_reply_text(v) for v in value) if t]
        return "\n".join(parts) or None
    if isinstance(value, dict):
        for key in ("messages", "message", "question", "result"):
            text = _reply_text(value.get(key))
            if text:
                return text
        return None
    return str(value)


def _attach_actions(session_id: str, api_response):
    """Add `suggested_actions` chips when this request listed numbered items
    (omni-staged.yaml `workflows[].actions`), or `empty_actions` when the list
    came back empty. Shape matches QuickActionItem."""
    workflow = selection.pop_fresh(session_id)
    if not workflow or not isinstance(api_response, dict) or api_response.get("status") == "fail":
        return api_response
    listed = selection.get_listed(session_id)
    empty = bool(listed) and not listed.get("items")
    actions = workflow_actions(workflow, empty=empty)
    if actions:
        api_response["suggested_actions"] = [
            {"id": 100 + i, "label": a.label, "icon_key": a.icon_key, "intent": a.intent,
             "placeholder": a.placeholder, "sort_order": i}
            for i, a in enumerate(actions)
        ]
    return api_response


def _in_reply_language(session_id: str, user_message: str, api_response):
    """Last line of defence for omni-staged.yaml `languages`: every reply text
    must be in the language of the user's last message (rewritten once if not)."""
    if not isinstance(api_response, dict) or api_response.get("status") == "fail":
        return api_response
    lang = language.reply_language(session_id, user_message)
    names = language.protected_names(user_message, session_id)
    result = api_response.get("result")
    def fix(text: str) -> str:
        # Right language, and names exactly as stored / typed (never re-scripted).
        return language.restore_names(language.enforce(text, lang, names), names)

    if isinstance(result, str):
        api_response["result"] = fix(result)
    elif isinstance(result, dict):
        for key in ("messages", "message", "question"):
            if isinstance(result.get(key), str):
                result[key] = fix(result[key])
    return api_response


def _remember(session_id: str, user_message: str, api_response):
    api_response = _in_reply_language(session_id, user_message, api_response)
    api_response = _attach_actions(session_id, api_response)
    reply = None
    if isinstance(api_response, dict) and api_response.get("status") != "fail":
        reply = _reply_text(api_response.get("result"))
    try:
        conversation_memory.record_turn(session_id, user_message, reply)
    except Exception as e:  # memory must never break a reply
        print(f"[memory] record failed for {session_id}: {e}")
    return api_response


def _call_main_flow_untimed(user_request: UserRequest):
    language.begin_turn(user_request.session_id, user_request.message, user_request.from_button)  # golden reference: the user's last message
    forget_paused_worker(user_request.session_id)  # a fresh message never resumes an old question
    selection.clear_queue(user_request.session_id)  # a fresh message abandons any pending picks
    return _remember(user_request.session_id, user_request.message, _main_flow(user_request))


def _last_exchange(session_id: str):
    """(Omni's last reply, the user message before it), or ("", "")."""
    try:
        history = conversation_memory.get_history(session_id)
    except Exception:
        return "", ""
    if not history or history[-1]["role"] != "assistant":
        return "", ""
    asked = next((m["content"] for m in reversed(history[:-1]) if m["role"] == "user"), "")
    return history[-1]["content"], asked


class ReportCardRequest(BaseModel):
    """A card button (查看全部 / 按工程睇 / 今年 ▾): its `spec` laid over the card's own ReportSpec."""
    session_id: str
    base_spec: dict
    spec: dict = {}
    label: str = ""


@router.post("/report-card")
def call_report_card(req: ReportCardRequest):
    """Runs a card action straight through the report engine — no router, no LLM routing, no
    steps — and answers like a chat reply. The language stays the conversation's (cards.actions)."""
    from finance_agent.services import report_engine
    language.begin_turn(req.session_id, req.label, from_button=True)
    lang = language.reply_language(req.session_id)
    merged = {**req.base_spec, **{k: v for k, v in req.spec.items() if k != "filters"}}
    merged["filters"] = {**(req.base_spec.get("filters") or {}), **(req.spec.get("filters") or {})}
    try:
        spec = report_engine.ReportSpec(**merged)
        result = report_engine.compute(spec, lang)
        text = report_engine.answer(req.label or result["metric_label"], result, language.instruction(lang))
        response = {"status": "success", "result": text, "report": result.get("block")}
    except Exception as e:
        print(f"[API] report-card failed: {e}")
        response = {"status": "fail", "result": "Sorry — I couldn't work out that report."}
    return _remember(req.session_id, req.label, response)


class ReportInsightRequest(BaseModel):
    """The Insight Agent strip under a report card (finance_agent/insight/)."""
    session_id: str
    spec: dict
    said: str = ""      # the reply sentence above the card, so the insight adds to it instead of repeating it


@router.post("/report-insight")
def call_report_insight(req: ReportInsightRequest):
    """What a card's numbers mean for the business, plus up to 2 chips. The app asks after it has shown a
    card whose `insight_lens` is set, so the card never waits for the LLM. Recomputed from the spec (fresh
    numbers; nothing from the client is trusted). status: success (+ insight) · none (nothing worth
    saying) · fail."""
    from finance_agent import insight
    lang = language.reply_language(req.session_id)
    try:
        block = insight.generate(req.spec, lang, said=req.said)
    except Exception as e:
        print(f"[API] report-insight failed: {e}")
        return {"status": "fail"}
    if not block:
        return {"status": "none"}
    try:   # follow-ups ("點解？", "點樣改善？") can see what was said
        conversation_memory.append(req.session_id, "assistant", block["text"])
    except Exception as e:
        print(f"[memory] insight not recorded for {req.session_id}: {e}")
    return {"status": "success", "insight": block}


class CoachChatRequest(BaseModel):
    """The owner talking to the coach about a report card (finance_agent/insight/)."""
    session_id: str
    message: str
    spec: dict          # the card the conversation is about


@router.post("/coach-chat")
def call_coach_chat(req: CoachChatRequest):
    """The coach answers the owner about the card (fresh numbers, recomputed from the spec). status:
    success (+ result, insight with the answer's table / paths / question) · handoff (a new request — the app
    sends it to Omni as usual; nothing is recorded here) · fail. With insights.trace on, `trace` carries the
    plan, the tool results and any rejected attempts, for debugging."""
    from finance_agent import insight
    from util_services.prompt_registry import insights_config
    language.begin_turn(req.session_id, req.message)
    lang = language.reply_language(req.session_id, req.message)
    try:
        history = conversation_memory.format_history(req.session_id)
    except Exception:
        history = ""
    try:
        out = insight.coach_reply(req.spec, lang, req.message, history)
    except Exception as e:
        print(f"[API] coach-chat failed: {e}")
        out = None
    extra = {"trace": (out or {}).get("trace")} if (insights_config() or {}).get("trace") and out else {}
    if out is None or out.get("failed"):
        return {"status": "fail", "result": "Sorry — the coach couldn't answer that. Try asking again.", **extra}
    if out.get("handoff"):
        return {"status": "handoff", **extra}
    try:
        conversation_memory.record_turn(req.session_id, req.message, out["block"]["text"])
    except Exception as e:
        print(f"[memory] coach turn not recorded for {req.session_id}: {e}")
    return {"status": "success", "result": out["answer"], "insight": out["block"], **extra}


@router.post("/agent-orchestrator")
def call_main_flow(user_request: UserRequest):
    return timing.run_timed(user_request.session_id, "agent-orchestrator", lambda: _call_main_flow_untimed(user_request))


def _call_resume_flow_untimed(human_feedback: HumanFeedbackRequest):
    if _is_new_question(human_feedback):
        # The user asked something new instead of answering the vendor-bill question: start afresh.
        return _call_main_flow_untimed(UserRequest(**human_feedback.model_dump()))
    language.begin_turn(human_feedback.session_id, human_feedback.message, human_feedback.from_button)  # golden reference: the user's last message
    return _remember(human_feedback.session_id, human_feedback.message, _resume_flow(human_feedback))


def _is_new_question(human_feedback: HumanFeedbackRequest) -> bool:
    """The user asked something new instead of answering Omni's vendor-bill question (LLM reads the reply)."""
    from finance_agent.domains.payable.payable_handler import asked_question
    from util_services.reply_reader import read_reply
    last, _ = _last_exchange(human_feedback.session_id)
    return asked_question(last) and read_reply(last, human_feedback.message) == "new_request"


@router.post("/resume-flow")
def call_resume_flow(human_feedback: HumanFeedbackRequest):
    return timing.run_timed(human_feedback.session_id, "resume-flow", lambda: _call_resume_flow_untimed(human_feedback))


def _call_finance_direct_untimed(req: FinanceDirectRequest):
    language.begin_turn(req.session_id, req.message, req.from_button)  # golden reference: the user's last message
    return _remember(req.session_id, req.message, _finance_direct(req))


@router.post("/finance")
def call_finance_direct(req: FinanceDirectRequest):
    return timing.run_timed(req.session_id, "finance", lambda: _call_finance_direct_untimed(req))


def _call_finance_resume_untimed(human_feedback: HumanFeedbackRequest):
    language.begin_turn(human_feedback.session_id, human_feedback.message, human_feedback.from_button)  # golden reference: the user's last message
    return _remember(human_feedback.session_id, human_feedback.message, _finance_resume(human_feedback))


@router.post("/finance/resume")
def call_finance_resume(human_feedback: HumanFeedbackRequest):
    return timing.run_timed(human_feedback.session_id, "finance-resume", lambda: _call_finance_resume_untimed(human_feedback))


# ---------------------------------------------------------------------------
# Streaming variants (Server-Sent Events). Same request bodies as the JSON routes.
# Events, one per `data:` line:
#   {"type": "step",   "event": "tool:create_job_tool", "label": "Saving the job"}
#   {"type": "result", ...exactly what the JSON route would have returned...}
# The first step is sent immediately, so the chat shows progress in well under 1s.
# ---------------------------------------------------------------------------
_STREAM_DONE = object()
_HEARTBEAT_S = 15


def _sse(session_id: str, run) -> StreamingResponse:
    events = progress.open_channel(session_id)
    outcome: dict = {}

    def worker():
        try:
            outcome["result"] = run()
        except Exception as e:  # never leave the stream hanging
            outcome["result"] = {"status": "fail", "result": str(e)}
        finally:
            events.put(_STREAM_DONE)

    threading.Thread(target=worker, daemon=True).start()

    def body():
        try:
            while True:
                try:
                    item = events.get(timeout=_HEARTBEAT_S)
                except Exception:
                    yield ": keep-alive\n\n"
                    continue
                if item is _STREAM_DONE:
                    break
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
            final = outcome.get("result")
            payload = final if isinstance(final, dict) else {"status": "success", "result": final}
            yield f"data: {json.dumps({'type': 'result', **payload}, ensure_ascii=False, default=str)}\n\n"
        finally:
            progress.close_channel(session_id)

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/agent-orchestrator/stream")
def stream_main_flow(user_request: UserRequest):
    return _sse(user_request.session_id, lambda: call_main_flow(user_request))


@router.post("/resume-flow/stream")
def stream_resume_flow(human_feedback: HumanFeedbackRequest):
    return _sse(human_feedback.session_id, lambda: call_resume_flow(human_feedback))


@router.post("/finance/stream")
def stream_finance_direct(req: FinanceDirectRequest):
    return _sse(req.session_id, lambda: call_finance_direct(req))


@router.post("/finance/resume/stream")
def stream_finance_resume(human_feedback: HumanFeedbackRequest):
    return _sse(human_feedback.session_id, lambda: call_finance_resume(human_feedback))


def _main_flow(user_request: UserRequest):
    print(f"[API] New Request: {user_request.session_id} | {user_request.message}\n")

    # Short-circuit: template-create intent -> request a single chat upload
    if _is_template_create_intent(user_request.message):
        print("[API] Template-create intent detected, returning in-chat upload action")
        return {
            "status": "success",
            "result": (
                "Sure. Please attach one document in chat and click confirm. "
                "I will use that file to create your template."
            ),
            "ui_action": {
                "type": "template_upload",
                "state": {"maxFiles": 1},
            },
        }

    try:
        # 1. EXECUTE THE FLOW
        result = agent_orchestrator(user_request)

        # 2. Check if main_flow returned an interrupt dict
        if isinstance(result, dict) and result.get("status") == "interrupt":
            return result

        # 3. HANDLE SUCCESS (Normal Completion)
        status, message = extract_response(result)
        return _with_attached_document({
            "status": status,
            "result": message
        }, result)

    except InterruptException as e:
        print(f"[API] ⏸️ Flow Interrupted (Custom)")
        interrupt_value = getattr(e, 'value', str(e))
        return {
            "status": "interrupt",
            "result": interrupt_value
        }

    except Exception as e:
        print(f"[API] ❌ Error: {e}")
        return {
            "status": "fail",
            "result": str(e)
        }


def _resume_flow(human_feedback: HumanFeedbackRequest):
    """Resume an interrupted orchestrator graph with the user's reply.

    The frontend posts here (via sendHumanFeedback → endpoints.resumeAgentOrchestrator)
    whenever its `isWaitingForFeedback` flag is true. Kept distinct from
    /agent-orchestrator so logs and traces clearly show resume vs. fresh-call paths.
    """
    print(f"[API] Resume Request: {human_feedback.session_id} | {human_feedback.message}\n")

    try:
        result = resume_agent_orchestrator(human_feedback)

        # If still paused (multi-round clarification), bubble the interrupt dict through.
        if isinstance(result, dict) and result.get("status") == "interrupt":
            return result
        if isinstance(result, dict) and result.get("status") == "fail":
            return result

        status, message = extract_response(result)
        return _with_attached_document({
            "status": status,
            "result": message,
        }, result)

    except Exception as e:
        print(f"[API] ❌ Resume error: {e}")
        return {
            "status": "fail",
            "result": str(e),
        }


def _finance_direct(req: FinanceDirectRequest):
    print(f"[API] Finance Direct: {req.session_id} | intent={req.intent} | {req.message}\n")

    try:
        selection.clear_queue(req.session_id)
        runs = _selection_runs(req)
        if runs:
            # "1", "1,3" or "all" after an action chip: run each picked item in turn.
            selection.set_queue(req.session_id, runs[1:])
            return _drain_queue(req.session_id, _run_selected(req.session_id, runs[0]))

        payload = {
            "user_input": req.message,
            "intents": [req.intent],
            "session_id": req.session_id,
            "active_context": req.context or None,
        }
        result = finance_agent_flow(payload)

        # Check if finance flow returned an interrupt dict
        if isinstance(result, dict) and result.get("status") == "interrupt":
            return result

        # Normal completion
        status, message = extract_response(result)
        return _with_attached_document({
            "status": status,
            "result": message,
        }, result)

    except Exception as e:
        print(f"[API] Error (finance direct): {e}")
        return {
            "status": "fail",
            "result": str(e),
        }


def _selection_runs(req: FinanceDirectRequest) -> list:
    """Queued runs when the message is a pick ("1", "1,3", "all") from the
    session's last numbered list and the intent is one of that list's actions."""
    listed = selection.get_listed(req.session_id)
    if not listed:
        return []
    action = next((a for a in workflow_actions(listed["workflow"]) if a.intent == req.intent), None)
    if action is None:
        return []
    picked = selection.parse_selection(req.message, len(listed["items"]))
    if not picked:
        return []
    trace("selection", session=req.session_id, intent=req.intent, picked=picked)
    return [
        selection.QueuedRun(intent=req.intent, item={**listed["items"][n - 1], "_request": action.request,
                                                     "_label": action.label},
                            position=i, total=len(picked))
        for i, n in enumerate(picked, 1)
    ]


def _run_header(run) -> str:
    item = run.item
    return f"**Job {run.position} of {run.total} — {item.get('job_no')} 「{item.get('title')}」**"


def _run_selected(session_id: str, run) -> dict:
    """Run one picked item as its own finance flow; returns an API response dict."""
    item = run.item
    text = item["_request"].format(label=item.get("_label", ""), job_no=item.get("job_no") or "",
                                   title=item.get("title") or "", client=item.get("client") or "")
    result = finance_agent_flow({
        "user_input": text,
        "intents": [run.intent],
        "session_id": session_id,
        "active_context": {"active_job_no": item.get("job_no")},
    })
    header = _run_header(run) if run.total > 1 else ""
    if isinstance(result, dict) and result.get("status") == "interrupt":
        selection.set_current(session_id, run)   # so the resumed reply keeps its header
        value = result.get("result")
        if header and isinstance(value, dict) and isinstance(value.get("messages"), str):
            value["messages"] = f"{header}\n{value['messages']}"
        return result
    status, message = extract_response(result)
    return _with_attached_document({
        "status": status,
        "result": f"{header}\n{message}" if header else message,
    }, result)


def _drain_queue(session_id: str, response: dict) -> dict:
    """After a completed run, start the next queued pick in the same request and
    combine the replies, stopping at the next question (interrupt) or failure."""
    while isinstance(response, dict) and response.get("status") == "success":
        run = selection.next_run(session_id)
        if run is None:
            break
        done = response.get("result") or ""
        nxt = _run_selected(session_id, run)
        if nxt.get("status") == "interrupt" and isinstance(nxt.get("result"), dict):
            nxt["result"]["messages"] = f"{done}\n\n{nxt['result'].get('messages', '')}"
            return nxt
        nxt["result"] = f"{done}\n\n{nxt.get('result') or ''}"
        if not nxt.get("attached_document") and response.get("attached_document"):
            nxt["attached_document"] = response["attached_document"]
        response = nxt
    if isinstance(response, dict) and response.get("status") == "fail":
        selection.clear_queue(session_id)
    return response


def _finance_resume(human_feedback: HumanFeedbackRequest):
    """Resume an interrupted finance-direct flow with the user's reply.

    A quotation/invoice started via /agent/finance interrupts inside the finance
    graph (its own checkpointer), NOT the orchestrator graph. This route resumes
    that graph directly via resume_agent. Kept separate from /resume-flow, which
    resumes the orchestrator graph.
    """
    print(f"[API] Finance Resume: {human_feedback.session_id} | {human_feedback.message}\n")

    try:
        result = resume_agent(human_feedback)

        # No pending interrupt to resume (completed flow, or a stale frontend
        # "waiting" flag after a restart). Route the message through the general
        # orchestrator instead, so non-financial input like "hi" gets a normal
        # reply rather than crashing the finance resume.
        if isinstance(result, dict) and result.get("status") == "no_interrupt":
            print("[API] Finance resume: no pending interrupt; routing to general orchestrator.")
            return _main_flow(UserRequest(
                session_id=human_feedback.session_id,
                message=human_feedback.message,
            ))

        # Multi-round: resume paused again on a follow-up clarification.
        if isinstance(result, dict) and result.get("status") == "interrupt":
            return result
        if isinstance(result, dict) and result.get("status") == "error":
            return {"status": "fail", "result": result.get("result", "Finance resume failed")}

        # resume_agent returns {"status", "result", "attached_document"} on completion.
        status, message = extract_response(result)
        paused = selection.pop_current(human_feedback.session_id)
        if paused and paused.total > 1:
            message = f"{_run_header(paused)}\n{message}"
        return _drain_queue(human_feedback.session_id, _with_attached_document({
            "status": status,
            "result": message,
        }, result))

    except Exception as e:
        print(f"[API] ❌ Finance resume error: {e}")
        return {
            "status": "fail",
            "result": str(e),
        }


@router.get("/quick-actions")
def get_quick_actions():
    rows = quick_action_db.list_active()
    return QuickActionsResponse(actions=[QuickActionItem(**r) for r in rows]).model_dump()


@router.get("/dashboard/jobs")
def list_dashboard_jobs():
    return {"jobs": get_dashboard_jobs()}


def _csv(value: str | None) -> list[str] | None:
    return [v.strip() for v in value.split(",") if v.strip()] if value else None


@router.get("/dashboard/jobs/page")
def list_jobs_page(year: int | None = None, start: str | None = None, end: str | None = None,
                   view: str = "open", stages: str | None = None, follow_up_only: bool = False,
                   job_type: str | None = None, client: str | None = None, sort: str | None = None,
                   vendor: str | None = None, q: str | None = None, lang: str | None = None):
    """工作 tab rows with their derived stage, grouped (api/services/jobs_page_service.py).
    year=0 means every year; start/end (YYYY-MM-DD) a custom period."""
    from api.services.jobs_page_service import jobs_page
    return jobs_page(year=year, start=start, end=end, view=view, stages=_csv(stages),
                     follow_up_only=follow_up_only, job_type=job_type, client=client, sort=sort,
                     vendor=vendor, q=q, lang_code=lang)


@router.get("/dashboard/jobs/tiles")
def jobs_page_tiles():
    """工作 tab grid: a count per open stage (every year), money on 待收款 / 待開發票,
    plus 已完成 this year, 未付供應商 and all jobs."""
    from api.services.jobs_page_service import jobs_tiles
    return jobs_tiles()


@router.get("/dashboard/jobs/page/summary")
def jobs_page_summary(year: int | None = None, start: str | None = None, end: str | None = None,
                      view: str = "open", stages: str | None = None, follow_up_only: bool = False,
                      job_type: str | None = None, client: str | None = None, vendor: str | None = None):
    """Year card + chip counts + result_count for the filter sheet."""
    from api.services.jobs_page_service import jobs_summary
    return jobs_summary(year=year, start=start, end=end, view=view, stages=_csv(stages),
                        follow_up_only=follow_up_only, job_type=job_type, client=client, vendor=vendor)


@router.get("/dashboard/quotations")
def list_dashboard_quotations():
    return {"quotations": get_dashboard_quotations()}


@router.get("/dashboard/invoices")
def list_dashboard_invoices():
    from api.services.dashboard_service import get_dashboard_invoices
    return {"invoices": get_dashboard_invoices()}


class InvoiceStatusUpdateRequest(BaseModel):
    status: str   # CREATED | ISSUED


@router.patch("/dashboard/invoices/{inv_no}/status")
def update_dashboard_invoice_status(inv_no: str, body: InvoiceStatusUpdateRequest):
    from api.services.dashboard_service import set_invoice_status
    result = set_invoice_status(inv_no, body.status)
    if result.get("error"):
        status = 404 if "not found" in result["error"] else 400
        raise HTTPException(status_code=status, detail=result["error"])
    return result


@router.get("/dashboard/receipts")
def list_dashboard_receipts():
    from api.services.dashboard_service import get_dashboard_receipts
    return {"receipts": get_dashboard_receipts()}


class ReceiptStatusUpdateRequest(BaseModel):
    status: str   # CREATED | ISSUED


@router.patch("/dashboard/receipts/{rec_no}/status")
def update_dashboard_receipt_status(rec_no: str, body: ReceiptStatusUpdateRequest):
    from api.services.dashboard_service import set_receipt_status
    result = set_receipt_status(rec_no, body.status)
    if result.get("error"):
        status = 404 if "not found" in result["error"] else 400
        raise HTTPException(status_code=status, detail=result["error"])
    return result


class ReceiptEditRequest(BaseModel):
    """Fields left out (null) are unchanged."""
    received_from: str | None = None
    payment_for: str | None = None
    date: str | None = None
    amount: float | None = None
    bank_name: str | None = None
    check_number: str | None = None


@router.put("/dashboard/receipts/{rec_no}")
def edit_dashboard_receipt(rec_no: str, body: ReceiptEditRequest):
    """Edit a receipt from its document Summary; returns the re-rendered receipt."""
    from api.services.dashboard_service import edit_receipt
    result = edit_receipt(rec_no, body.model_dump())
    if result.get("error"):
        status = 404 if "not found" in result["error"] else 400
        raise HTTPException(status_code=status, detail=result["error"])
    return render_dashboard_receipt(rec_no)


@router.get("/dashboard/receipts/{rec_no}/render")
def render_dashboard_receipt(rec_no: str):
    """Filled receipt template for preview, shaped like a chat attached_document. Read-only."""
    from finance_agent.domains.receipt.tools.fill_and_render_receipt_tool import fill_and_render_receipt_tool
    result = fill_and_render_receipt_tool(rec_no)
    if not isinstance(result, dict) or result.get("error"):
        raise HTTPException(status_code=404, detail=f"Receipt {rec_no} not found")
    number = result.get("receipt_no") or rec_no
    return {"document": {
        "id": number,
        "name": f"{number} Receipt",
        "doc_type": "receipt",
        "jsx_code": result.get("jsx_code"),
        "data": result.get("data") or {},
    }}


@router.get("/dashboard/summary")
def get_dashboard_summary(year: int | None = None):
    """Home page summary cards (jobs/quotations/invoices/revenue), scoped to
    a calendar year — defaults to the current year."""
    from datetime import date
    return get_home_summary(year or date.today().year)


@router.get("/dashboard/quotations/{quo_no}/render")
def render_dashboard_quotation(quo_no: str):
    """Filled quotation template for preview (same render the agent produces)."""
    doc = render_quotation_document(quo_no)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Quotation {quo_no} not found")
    return {"document": doc}


@router.get("/dashboard/invoices/{inv_no}/render")
def render_dashboard_invoice(inv_no: str):
    """Filled invoice template for preview (same render the agent attaches in chat).
    Read-only. Shaped like a chat attached_document."""
    from finance_agent.domains.invoice.tools.fill_and_render_invoice_tool import fill_and_render_invoice_tool
    result = fill_and_render_invoice_tool(inv_no)
    if not isinstance(result, dict) or result.get("error"):
        raise HTTPException(status_code=404, detail=f"Invoice {inv_no} not found")
    number = result.get("invoice_no") or inv_no
    return {"document": {
        "id": number,
        "name": f"{number} Invoice",
        "doc_type": result.get("doc_type") or "invoice",
        "jsx_code": result.get("jsx_code"),
        "data": result.get("data") or {},
    }}


@router.get("/dashboard/jobs/{job_id}")
def get_dashboard_job_detail(job_id: str):
    job = get_job_detail(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return {"job": job}


@router.delete("/dashboard/jobs/{job_id}")
def delete_dashboard_job_endpoint(job_id: str):
    deleted = delete_dashboard_job(job_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    return {"deleted": True, "id": job_id}


@router.delete("/dashboard/quotations/{quo_no}")
def delete_dashboard_quotation_endpoint(quo_no: str):
    """Delete a quotation (all its items, edits and signatures). 409 while an
    invoice issued from it still exists."""
    result = delete_dashboard_quotation(quo_no)
    if result.get("error"):
        raise HTTPException(status_code=result.get("status", 400), detail=result["error"])
    return result


class QuotationStatusUpdateRequest(BaseModel):
    status: str


@router.patch("/dashboard/quotations/{quo_no}/status")
def update_dashboard_quotation_status(quo_no: str, body: QuotationStatusUpdateRequest):
    result = set_quotation_status(quo_no, body.status)
    if result.get("error"):
        raise HTTPException(status_code=400, detail=result["error"])
    return result


class QuotationItemEdit(BaseModel):
    description: str
    quantity: float = 1
    unit: str = ""
    unit_price: float = 0


class QuotationEditRequest(BaseModel):
    """Fields left out (null) are unchanged. `items` replaces every line item;
    `fields` sets template props that aren't item data (remarks, company details)."""
    client_name: str | None = None
    client_address: str | None = None
    client_phone: str | None = None
    project_name: str | None = None
    date: str | None = None
    items: list[QuotationItemEdit] | None = None
    fields: dict[str, str] | None = None


class QuotationSignRequest(BaseModel):
    """`image` is a PNG data URL; null clears the signature. `date` defaults to today."""
    field_key: str
    image: str | None = None
    date: str | None = None


def _document_or_400(result: dict):
    if result.get("error"):
        status = 404 if "not found" in result["error"] else 400
        raise HTTPException(status_code=status, detail=result["error"])
    return {"document": result}


@router.put("/dashboard/quotations/{quo_no}")
def edit_dashboard_quotation(quo_no: str, body: QuotationEditRequest):
    """Edit a quotation from its document Summary; returns the re-rendered document."""
    return _document_or_400(edit_quotation(
        quo_no,
        client_name=body.client_name,
        client_address=body.client_address,
        client_phone=body.client_phone,
        project_name=body.project_name,
        date_issued=body.date,
        items=[i.model_dump() for i in body.items] if body.items is not None else None,
        fields=body.fields,
    ))


@router.put("/dashboard/quotations/{quo_no}/signature")
def sign_dashboard_quotation(quo_no: str, body: QuotationSignRequest):
    """Save or clear one signature on the quotation; returns the re-rendered document."""
    return _document_or_400(sign_quotation(quo_no, body.field_key, body.image, body.date))


# ── Omni chat sessions (POC: data_local_storage/chat_storage/<id>.json) ──

class ChatSessionSaveRequest(BaseModel):
    """The app's full chat snapshot, stored as-is."""
    user_id: str | None = None
    snapshot: dict


def _chat_session_path_or_400(session_id: str) -> None:
    if not chat_session_store.valid_session_id(session_id):
        raise HTTPException(status_code=400, detail="Invalid session id.")


@router.get("/chat-sessions")
def list_chat_sessions(user_id: str | None = None):
    """Past conversations (summaries only), newest first."""
    return {"sessions": chat_session_store.list_sessions(user_id)}


@router.get("/chat-sessions/{session_id}")
def get_chat_session(session_id: str):
    _chat_session_path_or_400(session_id)
    record = chat_session_store.get(session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"session_id": session_id, "snapshot": record.get("snapshot") or {}}


@router.put("/chat-sessions/{session_id}")
def save_chat_session(session_id: str, body: ChatSessionSaveRequest):
    _chat_session_path_or_400(session_id)
    return {"session": chat_session_store.save(session_id, body.user_id, body.snapshot)}


@router.delete("/chat-sessions/{session_id}")
def delete_chat_session(session_id: str):
    _chat_session_path_or_400(session_id)
    if not chat_session_store.delete(session_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Dictation for the iOS chat bar: the app records the user's voice and sends it
# here; `locale` is the app's speech locale (zh-HK, en-US…) and picks the
# Chinese script. Model: DICTATION_STT_MODEL — see util_services/speech_to_text.py.
# ---------------------------------------------------------------------------
_MAX_DICTATION_BYTES = 15 * 1024 * 1024   # ~4 min of 16 kHz mono 16-bit WAV


class TranscriptionResponse(BaseModel):
    text: str


@router.post("/transcribe", response_model=TranscriptionResponse)
async def transcribe_audio(file: UploadFile = File(...), locale: str | None = Form(None)):
    audio = await file.read()
    if len(audio) > _MAX_DICTATION_BYTES:
        raise HTTPException(status_code=413, detail="Recording is too long — keep dictation under a few minutes.")
    try:
        # The provider call is blocking; keep it off the event loop.
        text = await asyncio.to_thread(
            speech_to_text.transcribe, audio, file.filename or "dictation.wav", locale or None
        )
    except speech_to_text.TranscriptionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return TranscriptionResponse(text=text)


app.include_router(router)
app.include_router(job_router)
if reconciliation_dashboard_router:
    app.include_router(reconciliation_dashboard_router)
if statement_upload_router:
    app.include_router(statement_upload_router)


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "message": "Main Flow API is running",
        "version": "1.0.0"
    }


if __name__ == '__main__':
    import os
    # BIND_HOST=0.0.0.0 exposes the server on the LAN (e.g. for the iOS client).
    uvicorn.run(
        "main_server:app",
        host=os.environ.get("BIND_HOST", "127.0.0.1"),
        port=8000,
        reload=True
    )
