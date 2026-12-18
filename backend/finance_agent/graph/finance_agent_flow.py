import sqlite3
from typing import Any, Dict, Optional, List, cast
from langgraph.types import Command
from langgraph.graph import StateGraph
from langgraph.checkpoint.sqlite import SqliteSaver
from langchain_core.runnables import RunnableConfig
from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.graph.agent_registry import AGENT_NODES, STATIC_EDGES, CONDITIONAL_EDGES
from core.utils.exceptions import InterruptException
from core.api_contract.request_models import HumanFeedbackRequest
from util_services.conversation_memory import format_history
from util_services import entity_memory
from util_services.timing import timed_node
from shared.constants import BACKEND_DIR

# ------------------------------------------------------------------------------
# Checkpointer
# ------------------------------------------------------------------------------
conn = sqlite3.connect(str(BACKEND_DIR / "finance_agent_checkpoints.sqlite"), check_same_thread=False)
memory = SqliteSaver(conn)

# ------------------------------------------------------------------------------
# Build graph
# ------------------------------------------------------------------------------
workflow_builder = StateGraph(FinanceAgentState)

for agent_name, node in AGENT_NODES.items():
    workflow_builder.add_node(agent_name, timed_node("finance", agent_name, node))

for source, path in STATIC_EDGES:
    workflow_builder.add_edge(source, path)

for edge in CONDITIONAL_EDGES:
    workflow_builder.add_conditional_edges(
        source=edge["source"],
        path=edge["path"],
    )

workflow_builder.set_entry_point("intent_analyzer")
graph = workflow_builder.compile(checkpointer=memory)


def finance_agent_flow(payload: dict) -> Dict[str, Any]:
    initial_state = {
        "user_input": payload["user_input"],
        "session_id": payload.get("session_id", "default"),
        "agent_type": payload.get("agent_type", "finance_agent"),
        # The frontend reuses one session_id (= thread_id) per chat, so the
        # checkpointer carries state across runs. A clarification reply resumes
        # mid-graph via resume_agent() (Command(resume=...)), NOT through this
        # function — so every finance_agent_flow() call is a brand-new request
        # and MUST start with clean classification/extraction state. Otherwise a
        # new request inherits the previous task's intents + extracted_info and
        # silently replays it (e.g. "create a new job" re-running the last
        # quotation with the old client). Reset all per-request fields here.
        "index": 0,
        "handler_result": None,
        "next_handlers": None,
        "finance_flow_output": None,
        "attached_document": None,
        "report": None,
        "active_context": payload.get("active_context"),
        # Re-classify intent and re-extract every request. Passing the key
        # explicitly (even as None) overwrites the stale checkpointed value;
        # omitting it would let the previous run's value persist. intents=None
        # makes intent_analyzer re-run the LLM instead of short-circuiting.
        "intents": payload.get("intents"),
        "unsupported_intents": None,
        # Same conversation window the orchestrator reads (prior turns only).
        "conversation_history": format_history(payload.get("session_id", "default")),
        "finance_entities": entity_memory.get(payload.get("session_id", "default")),
        "extracted_info": None,
        "request_transcript": [f"User: {payload['user_input']}"],
        "template_fields": None,
        "missing_fields": None,
        "optional_missing_fields": None,
        "optional_asked": False,
        "unit_asked": 0,
        "human_clarification_flag": False,
        "pending_next_step": None,
        # Scope / job-choice confirmation flags start clean each request; they
        # persist correctly across the interrupt/resume within a single request.
        "awaiting_invoice_scope": False,
        "invoice_scope_confirmed": False,
        "awaiting_delete_confirm": False,
        "delete_confirmed": None,
        "awaiting_job_choice": False,
        "job_choice_confirmed": False,
        "job_candidates": None,
        "copy_source_quo_no": None,
        "copy_source_candidates": None,
        "awaiting_copy_source": False,
        "copy_contact_asked": False,
        "copy_draft": None,
        "awaiting_copy_confirm": False,
        "copy_confirmed": None,
        "clarification_override": None,
    }

    session_id = payload.get("session_id", "default")
    user_id = payload.get("user_id")

    config = RunnableConfig(
        configurable={
            "thread_id": session_id,
            "user_id": user_id,
        }
    )

    try:
        result = graph.invoke(initial_state, config=config)

        # ------------------------------------------------------------------
        # Interrupt detection (LangGraph 0.2.x):
        #   graph.invoke() returns the partial state when interrupt() fires.
        #   Check the checkpoint snapshot for pending tasks with interrupts.
        # ------------------------------------------------------------------
        snapshot = graph.get_state(config)
        pending_interrupts = []
        for task in snapshot.tasks:
            pending_interrupts.extend(getattr(task, "interrupts", []))

        if pending_interrupts:
            interrupt_info = pending_interrupts[0]
            value = getattr(interrupt_info, "value", {})
            print(f"[INTERRUPT][finance_agent_flow]: {value}")
            return {
                "status": "interrupt",
                "session_id": session_id,
                "result": value,
            }

    except Exception as e:
        return {
            "status": "error",
            "result": {
                "finance_flow_output": "Finance agent encountered an error. Please try again.",
                "error": str(e),
            },
        }

    # No supported workflow: report it explicitly so the orchestrator replies
    # with the fixed fallback instead of letting an LLM improvise.
    if not result.get("intents"):
        return {
            "status": "unsupported",
            "result": result.get("finance_flow_output", ""),
            "unsupported_intents": result.get("unsupported_intents") or [],
        }

    # Success - return with status
    return {
        "status": "success",
        "result": result.get("finance_flow_output", ""),
        "attached_document": result.get("attached_document"),
        "report": result.get("report"),
        # report:query answers quote computed numbers: the orchestrator must not re-phrase them.
        "verbatim": bool({"report:query", "payable:record"} & set(result.get("intents") or [])),
        "next_step": result.get("pending_next_step"),
    }

def resume_agent(user_request: HumanFeedbackRequest):
    config: RunnableConfig = {
        "configurable": {
            "thread_id": user_request.session_id,
        }
    }
    print("[FINANCE_AGENT][resume_agent] Resuming with feedback:", user_request.message)

    # Guard: only resume if this thread actually has a pending interrupt. Without
    # one (completed flow, or a stale frontend "waiting" flag after a restart),
    # invoking Command(resume=...) writes to no channel and LangGraph raises
    # "Must write to at least one of ...". Signal the caller to route fresh instead.
    try:
        snapshot = graph.get_state(config)
        has_interrupt = any(getattr(task, "interrupts", None) for task in snapshot.tasks)
    except Exception:
        has_interrupt = False
    if not has_interrupt:
        print("[FINANCE_AGENT][resume_agent] No pending interrupt to resume.")
        return {"status": "no_interrupt", "result": ""}

    resume_state = {
        "human_feedback": [user_request.message],
    }

    try:
        command = Command(resume=resume_state)
        result = graph.invoke(command, config)

        # Check for another interrupt via snapshot
        snapshot = graph.get_state(config)
        pending_interrupts = []
        for task in snapshot.tasks:
            pending_interrupts.extend(getattr(task, "interrupts", []))

        if pending_interrupts:
            value = getattr(pending_interrupts[0], "value", {})
            print(f"[INTERRUPT][finance_agent resume]: {value}")
            return {
                "status": "interrupt",
                "session_id": user_request.session_id,
                "result": value,
            }

        # Success - return finance flow output (+ rendered document, if any)
        print("[FINANCE_AGENT][resume_agent] Flow completed successfully")
        return {
            "status": "success",
            "result": result.get("finance_flow_output", ""),
            "attached_document": result.get("attached_document"),
        "report": result.get("report"),
        # report:query answers quote computed numbers: the orchestrator must not re-phrase them.
        "verbatim": bool({"report:query", "payable:record"} & set(result.get("intents") or [])),
            "next_step": result.get("pending_next_step"),
        }

    except Exception as e:
        print(f"[ERROR][finance_agent resume]: {str(e)}")
        return {
            "status": "error",
            "result": str(e)
        }

    # # 1) final_response
    # final_response: str = "No response from finance agent"
    # if isinstance(state, dict):
    #     fr = state.get("final_response") or state.get("response") or state.get("answer")
    #     if isinstance(fr, str) and fr.strip():
    #         final_response = fr
    #
    # # 2) intent
    # intent: Optional[str] = None
    # if isinstance(state, dict):
    #     it = state.get("intent") or state.get("identified_intent") or state.get("finance_intent")
    #     if isinstance(it, str):
    #         intent = it
    #
    # # 3) missing_fields
    # missing_fields: List[str] = []
    # if isinstance(state, dict):
    #     mf = (
    #         state.get("missing_fields")
    #         or state.get("missing_required_fields")
    #         or state.get("validation_missing_fields")
    #     )
    #     if isinstance(mf, list):
    #         # 只保留字符串，避免类型污染
    #         missing_fields = [x for x in mf if isinstance(x, str)]
    #
    # needs_clarification: bool = len(missing_fields) > 0
    #
    # # 4) patch (type-safe: always Dict[str, Any])
    # patch: Dict[str, Any] = {}
    # if isinstance(state, dict):
    #     patch_candidate = (
    #         state.get("patch")
    #         or state.get("state_patch")
    #         or state.get("extracted_data")
    #         or state.get("extracted_job_data")
    #         or state.get("quotation_data")
    #     )
    #
    #     jsonable = _to_jsonable(patch_candidate)
    #     patch = _ensure_dict(jsonable)
    #
    # return {
    #     "status": "success",
    #     "result": {
    #         "final_response": final_response,
    #         "needs_clarification": needs_clarification,
    #         "missing_fields": missing_fields,
    #         "patch": patch,
    #         "intent": intent,
    #     },
    # }


# ---------------------------- #
#          HELPER              #
# ---------------------------- #
def _to_jsonable(obj: Any) -> Any:
    """Best-effort convert to JSON-serializable structure."""
    try:
        if obj is None:
            return None
        # pydantic v2
        if hasattr(obj, "model_dump"):
            return obj.model_dump()
        # pydantic v1
        if hasattr(obj, "dict"):
            return obj.dict()
        if isinstance(obj, dict):
            return {k: _to_jsonable(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [_to_jsonable(x) for x in obj]
        return obj
    except Exception:
        return str(obj)


def _ensure_dict(value: Any) -> Dict[str, Any]:
    """Force the value to become Dict[str, Any] for type safety."""
    if isinstance(value, dict):
        # cast keys to str for typing (runtime doesn't enforce)
        return cast(Dict[str, Any], value)
    if value is None:
        return {}
    return {"_extracted": value}