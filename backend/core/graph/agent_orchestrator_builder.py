import sqlite3
from typing import cast

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from shared.constants import BACKEND_DIR
from langgraph.graph import StateGraph
from langgraph.types import Command

from ..state.agent_orchestrator_state import AgentOrchestratorState
from .registry import AGENT_NODES, STATIC_EDGES, CONDITIONAL_EDGES
from ..api_contract.request_models import UserRequest, HumanFeedbackRequest
from ..utils.exceptions import InterruptException
from util_services.timing import timed_node

# -------------------------
# Checkpointer
# -------------------------
# Required for interrupt/resume to work — without it LangGraph cannot persist
# paused state, so Command(resume=...) has nothing to resume from.
_checkpoint_conn = sqlite3.connect(str(BACKEND_DIR / "agent_orchestrator_checkpoints.sqlite"), check_same_thread=False)
memory = SqliteSaver(_checkpoint_conn)

# -------------------------
# Build graph
# -------------------------
workflow_builder = StateGraph(AgentOrchestratorState)

for node_name, node in AGENT_NODES.items():
    workflow_builder.add_node(node_name, timed_node("core", node_name, node))

for source, target in STATIC_EDGES:
    workflow_builder.add_edge(source, target)

for edge in CONDITIONAL_EDGES:
    workflow_builder.add_conditional_edges(
        edge["source"],
        edge["path"],
        edge["path_map"],
    )

workflow_builder.set_entry_point("intent_analyzer")
graph = workflow_builder.compile(checkpointer=memory)  # durable SqliteSaver, keyed by thread_id


# ---------------------------------------------------------------#
#                 AGENT ORCHESTRATOR ENTRYPOINT                  #
# ---------------------------------------------------------------#
def _format_reconcile_exceptions(context: dict | None) -> str:
    """Compact one-line context block for reconcile exception rows passed by the
    frontend, so the agent can act on them ("create the missing invoice for X")
    without the user re-typing amounts/dates."""
    exceptions = (context or {}).get("reconcile_exceptions")
    if not isinstance(exceptions, list) or not exceptions:
        return ""
    parts = []
    for row in exceptions:
        if not isinstance(row, dict):
            continue
        parts.append(
            f"{row.get('date', '?')} {row.get('direction', '?')} "
            f"{row.get('amount', '?')} {row.get('counterparty_name') or 'unknown counterparty'} "
            f"({row.get('reason', '')})"
        )
    if not parts:
        return ""
    return (
        "\n\n[Context — current bank reconciliation exceptions needing documents: "
        + "; ".join(parts)
        + "]"
    )


def agent_orchestrator(user_request: UserRequest):
    sid = user_request.session_id

    initial_state = {
        "user_input": user_request.message + _format_reconcile_exceptions(user_request.context),
        "session_id": sid,
        "active_context": user_request.context,
        # The checkpointer keeps state per session, so reset this turn's results
        # explicitly — otherwise last turn's agent responses / clarification leak
        # into this turn's reply (e.g. a greeting seeing an old "unsupported").
        # pending_next_step is intentionally kept: a bare "yes" answers last turn's offer.
        "intents": [],
        "identified_agents": [],
        "agent_responses_summary": {},
        "routed_agents": [],
        "no_subagent_needed": True,
        "needs_clarification": False,
        "missing_fields": [],
        "clarification_questions": [],
        "final_response": None,
    }

    config = cast(RunnableConfig, {
        "configurable": {
            "thread_id": sid,
            # "checkpoint_ns": "main", # Optional
        }
    })

    try:
        result = graph.invoke(initial_state, config=config)

        # LangGraph 0.2.x exposes pending interrupts via get_state(...).tasks[*].interrupts
        # (NOT the v0.4+ "__interrupt__" key). Probe after invoke to detect a paused graph.
        interrupt_value = _peek_pending_interrupt(config)
        if interrupt_value is not None:
            raise InterruptException(
                state=result,
                value=interrupt_value,
                resumable=True,
                ns=None,
            )

    except InterruptException as interrupt:
        print(f"[INTERRUPT][agent_orchestrator]: {interrupt.value}")
        return _handle_interrupt_exception(interrupt, config, user_request.session_id)

    return result.get("final_response")


# ---------------------------------------------------------------#
#                    RESUME ORCHESTRATOR FLOW                    #
# ---------------------------------------------------------------#
def resume_agent_orchestrator(human_feedback: HumanFeedbackRequest):
    config = cast(RunnableConfig, {
        "configurable": {
            "thread_id": human_feedback.session_id,
        }
    })

    # Guard: refuse to resume a session that has no pending interrupt.
    # Without this, graph.invoke(Command(resume=...)) on a fresh session restarts
    # the flow with feedback bound to nothing, producing confusing behavior.
    if _peek_pending_interrupt(config) is None:
        return {
            "status": "fail",
            "session_id": human_feedback.session_id,
            "result": (
                f"No interrupted flow found for session '{human_feedback.session_id}'. "
                "Send a fresh request via /agent/agent-orchestrator first."
            ),
        }

    # Command(resume=...) passes the value directly to the interrupt() call inside the Orchestrator
    command = Command(resume=human_feedback.message)

    try:
        result = graph.invoke(command, config=config)

        # Multi-round case: the graph may pause AGAIN on a follow-up clarification.
        interrupt_value = _peek_pending_interrupt(config)
        if interrupt_value is not None:
            raise InterruptException(
                state=result,
                value=interrupt_value,
                resumable=True,
                ns=None,
            )

    except InterruptException as interrupt:
        print(f"[INTERRUPT][resume_agent_orchestrator]: Still interrupted - {interrupt.value}")
        return _handle_interrupt_exception(interrupt, config, human_feedback.session_id)

    return result.get("final_response")


def _peek_pending_interrupt(config: RunnableConfig):
    """Return the pending interrupt value for this thread, or None if not paused.

    Uses LangGraph 0.2.x's get_state(...).tasks[*].interrupts surface. Returns
    the .value of the first interrupt found.
    """
    snapshot = graph.get_state(config)
    for task in snapshot.tasks or []:
        interrupts = getattr(task, "interrupts", None) or []
        if interrupts:
            return interrupts[0].value
    return None


# ---------------------------------------------------------------#
#                      HELPER FUNCTIONS                          #
# ---------------------------------------------------------------#

def _handle_interrupt_exception(
        interrupt: InterruptException,
        config: RunnableConfig,
        session_id: str
) -> dict:
    """
    Handle InterruptException by extracting metadata.
    """
    # Extract interrupt metadata
    interrupt_value = interrupt.value if isinstance(interrupt.value, dict) else {}

    # In v0.4 with native interrupt(), we don't necessarily need to manually save
    # 'interrupted_agent' to state because the graph pauses exactly at the line of code
    # inside the node. However, we extract it for the UI/API response.
    messages = interrupt_value.get("messages", str(interrupt.value))

    return {
        "status": "interrupt",
        "session_id": session_id,
        "result": messages
    }
