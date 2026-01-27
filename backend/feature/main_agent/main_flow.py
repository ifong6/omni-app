import sqlite3
import uuid
from typing import cast

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import StateGraph
from langgraph.types import Command

from .config.MainFlowState import MainFlowState
from .config.agent_registry import AGENT_NODES, STATIC_EDGES, CONDITIONAL_EDGES
from .utils.Request.UserRequest import UserRequest, HumanFeedbackRequest
from .utils.Exception.InterrutpException import InterruptException

# -------------------------
# Checkpointer
# -------------------------
conn = sqlite3.connect("./main_flow_checkpoints.sqlite", check_same_thread=False)
memory = SqliteSaver(conn)

# -------------------------
# Build graph
# -------------------------
workflow_builder = StateGraph(MainFlowState)

for node_name, node in AGENT_NODES.items():
    workflow_builder.add_node(node_name, node)

for source, target in STATIC_EDGES:
    workflow_builder.add_edge(source, target)

for edge in CONDITIONAL_EDGES:
    workflow_builder.add_conditional_edges(
        edge["source"],
        edge["path"],
        edge["path_map"],
    )

workflow_builder.set_entry_point("intent_analyzer")
graph = workflow_builder.compile(checkpointer=memory)


# ---------------------------------------------------------------#
#                      MAIN AGENTIC FLOW                          #
# ---------------------------------------------------------------#
def main_flow(user_request: UserRequest):
    sid = user_request.session_id

    initial_state = {
        "user_input": user_request.message,
        "session_id": sid,
    }

    config = cast(RunnableConfig, {
        "configurable": {
            "thread_id": sid,
            # "checkpoint_ns": "main", # Optional
        }
    })

    try:
        # In v0.4+, invoke captures interrupts and returns them in the result dict
        result = graph.invoke(initial_state, config=config)

        if "__interrupt__" in result:
            interrupt_info = result["__interrupt__"][0]
            # We raise the exception here to standardize the API response format
            raise InterruptException(
                state=result,
                value=interrupt_info.value,
                resumable=True,
                ns=None,
            )

    except InterruptException as interrupt:
        print(f"[INTERRUPT][main_flow]: {interrupt.value}")
        return _handle_interrupt_exception(interrupt, config, user_request.session_id)

    return result.get("final_response")


# ---------------------------------------------------------------#
#                      RESUME AGENTIC FLOW                        #
# ---------------------------------------------------------------#
def resume_main_flow(human_feedback: HumanFeedbackRequest):
    config = cast(RunnableConfig, {
        "configurable": {
            "thread_id": human_feedback.session_id,
        }
    })

    # Command(resume=...) passes the value directly to the interrupt() call inside the Orchestrator
    command = Command(resume=human_feedback.message)

    try:
        result = graph.invoke(command, config=config)

        # Check if there is ANOTHER interrupt (e.g. agent asks another question)
        if "__interrupt__" in result:
            interrupt_info = result["__interrupt__"][0]
            raise InterruptException(
                state=result,
                value=interrupt_info.value,
                resumable=True,
                ns=None,
            )

    except InterruptException as interrupt:
        print(f"[INTERRUPT][resume_main_flow]: Still interrupted - {interrupt.value}")
        return _handle_interrupt_exception(interrupt, config, human_feedback.session_id)

    return result.get("final_response")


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