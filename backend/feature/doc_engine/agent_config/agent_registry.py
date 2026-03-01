from langgraph.constants import END
from app.finance_agent.intent_analyzer import intent_analyzer_node
from app.finance_agent.info_extractor import info_extractor_node
from app.finance_agent.clarifier import clarifier_node
from app.finance_agent.planner import planner_node
from app.finance_agent.company.company_crud_handler import company_crud_handler_node
from app.finance_agent.job_list.job_crud_handler import job_crud_handler_node
from app.finance_agent.quotation.quotation_crud_handler import quotation_crud_handler_node
from app.finance_agent.final_response_node import final_response_node
from app.finance_agent.agent_config.FinanceAgentState import FinanceAgentState

AGENT_NODES = {
    "intent_analyzer": intent_analyzer_node,
    "info_extractor": info_extractor_node,
    "clarifier": clarifier_node,
    "planner": planner_node,
    "company_crud_handler": company_crud_handler_node,
    "job_crud_handler": job_crud_handler_node,
    "quotation_crud_handler": quotation_crud_handler_node,
    "final_response_node": final_response_node,
}

STATIC_EDGES = [
    ("intent_analyzer", "info_extractor"),
    ("clarifier", "info_extractor"),  # Always loops back after user provides more info
    ("final_response_node", END),
]

CONDITIONAL_EDGES = [
    # info_extractor routes based on completeness
    {
        "source": "info_extractor",
        "path": lambda state: "clarifier" if state.human_clarification_flag else "planner",
        "path_map": {
            "clarifier": "clarifier",
            "planner": "planner",
        }
    },
    # planner routes to handlers
    {
        "source": "planner",
        "path": lambda state: route_to_next_handler(state),
        "path_map": {
            "job_crud_handler": "job_crud_handler",
            "quotation_crud_handler": "quotation_crud_handler",
            "company_crud_handler": "company_crud_handler",
            "final_response_node": "final_response_node"
        }
    },
    # handlers route to next handler or final response
    {
        "source": "job_crud_handler",
        "path": lambda state: route_to_next_handler(state),
        "path_map": {
            "job_crud_handler": "job_crud_handler",
            "quotation_crud_handler": "quotation_crud_handler",
            "company_crud_handler": "company_crud_handler",
            "final_response_node": "final_response_node"
        }
    },
    {
        "source": "quotation_crud_handler",
        "path": lambda state: route_to_next_handler(state),
        "path_map": {
            "job_crud_handler": "job_crud_handler",
            "quotation_crud_handler": "quotation_crud_handler",
            "company_crud_handler": "company_crud_handler",
            "final_response_node": "final_response_node"
        }
    },
    {
        "source": "company_crud_handler",
        "path": lambda state: route_to_next_handler(state),
        "path_map": {
            "job_crud_handler": "job_crud_handler",
            "quotation_crud_handler": "quotation_crud_handler",
            "company_crud_handler": "company_crud_handler",
            "final_response_node": "final_response_node"
        }
    }
]

def route_to_next_handler(state: FinanceAgentState):
    print(f"  [DEBUG] route_to_next_handler called")
    print(f"  [DEBUG] state.next_handlers: {state.next_handlers}")
    print(f"  [DEBUG] state.index: {state.index}")

    # No handlers planned - go to final response
    if not state.next_handlers:
        print(f"  [DEBUG] No next_handlers found, routing to 'final_response_node'")
        return "final_response_node"

    # All handlers executed - go to final response
    if state.index >= len(state.next_handlers):
        print(f"  [DEBUG] Index {state.index} >= len({len(state.next_handlers)}), all handlers complete, routing to 'final_response_node'")
        return "final_response_node"

    # Route to next handler in sequence
    next_handler = state.next_handlers[state.index]
    print(f"  [DEBUG] Routing to handler: {next_handler}")
    return next_handler