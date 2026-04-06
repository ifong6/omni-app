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

# ------------------------------------------------------------------------------
# Checkpointer
# ------------------------------------------------------------------------------
conn = sqlite3.connect("./finance_agent_checkpoints.sqlite", check_same_thread=False)
memory = SqliteSaver(conn)

# ------------------------------------------------------------------------------
# Build graph
# ------------------------------------------------------------------------------
workflow_builder = StateGraph(FinanceAgentState)

for agent_name, node in AGENT_NODES.items():
    workflow_builder.add_node(agent_name, node)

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
        "agent_type": payload.get("agent_type", "finance_agent"),
    }
    if payload.get("intents"):
        initial_state["intents"] = payload["intents"]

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

    # Success - return with status
    return {
        "status": "success",
        "result": result.get("finance_flow_output", "")
    }

def resume_agent(user_request: HumanFeedbackRequest):
    config: RunnableConfig = {
        "configurable": {
            "thread_id": user_request.session_id,
        }
    }
    resume_state = {
        "human_feedback": [user_request.message],
    }

    print("[FINANCE_AGENT][resume_agent] Resuming with feedback:", user_request.message)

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

        # Success - return finance flow output
        print("[FINANCE_AGENT][resume_agent] Flow completed successfully")
        return result.get("finance_flow_output")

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