from langgraph.constants import END
from finance_agent.nodes.intent_analyzer import intent_analyzer_node
from finance_agent.nodes.template_field_resolver import template_field_resolver_node
from finance_agent.nodes.info_extractor import info_extractor_node
from finance_agent.nodes.clarifier import clarifier_node
from finance_agent.nodes.planner import planner_node
from finance_agent.nodes.template_filler import template_filler_node
from finance_agent.domains.job_list.job_crud_handler import job_crud_handler_node
from finance_agent.domains.quotation.quotation_crud_handler import quotation_crud_handler_node
from finance_agent.domains.invoice.invoice_crud_handler import invoice_crud_handler_node
from finance_agent.domains.receipt.receipt_crud_handler import receipt_crud_handler_node
from finance_agent.domains.report.report_handler import report_handler_node
from finance_agent.domains.payable.payable_handler import payable_handler_node
from finance_agent.nodes.final_response_node import final_response_node
from finance_agent.state.FinanceAgentState import FinanceAgentState

AGENT_NODES = {
    "intent_analyzer": intent_analyzer_node,
    "template_field_resolver": template_field_resolver_node,
    "info_extractor": info_extractor_node,
    "clarifier": clarifier_node,
    "planner": planner_node,
    "template_filler": template_filler_node,
    "job_crud_handler": job_crud_handler_node,
    "quotation_crud_handler": quotation_crud_handler_node,
    "invoice_crud_handler": invoice_crud_handler_node,
    "receipt_crud_handler": receipt_crud_handler_node,
    "report_handler": report_handler_node,
    "payable_handler": payable_handler_node,
    "final_response_node": final_response_node,
}

# Every handler routes to the next planned handler (or final response); all
# handlers share the same destination map.
_HANDLER_PATH_MAP = {
    "job_crud_handler": "job_crud_handler",
    "quotation_crud_handler": "quotation_crud_handler",
    "invoice_crud_handler": "invoice_crud_handler",
    "receipt_crud_handler": "receipt_crud_handler",
    "report_handler": "report_handler",
    "payable_handler": "payable_handler",
    "final_response_node": "final_response_node",
}

STATIC_EDGES = [
    ("template_field_resolver", "info_extractor"),
    ("clarifier", "info_extractor"),  # Always loops back after user provides more info
    ("planner", "template_filler"),  # Insert template_filler after planner
    ("final_response_node", END),
]

CONDITIONAL_EDGES = [
    # No supported workflow for the request -> straight to the fallback reply
    {
        "source": "intent_analyzer",
        "path": lambda state: "final_response_node" if not state.get("intents") else "template_field_resolver",
        "path_map": {
            "template_field_resolver": "template_field_resolver",
            "final_response_node": "final_response_node",
        }
    },
    # info_extractor routes based on completeness
    {
        "source": "info_extractor",
        "path": lambda state: "clarifier" if state.get("human_clarification_flag") else "planner",
        "path_map": {
            "clarifier": "clarifier",
            "planner": "planner",
        }
    },
    # template_filler routes to handlers (inserted after planner)
    {
        "source": "template_filler",
        "path": lambda state: route_to_next_handler(state),
        "path_map": dict(_HANDLER_PATH_MAP),
    },
    # handlers route to next handler or final response
    {
        "source": "job_crud_handler",
        "path": lambda state: route_to_next_handler(state),
        "path_map": dict(_HANDLER_PATH_MAP),
    },
    {
        "source": "report_handler",
        "path": lambda state: route_to_next_handler(state),
        "path_map": dict(_HANDLER_PATH_MAP),
    },
    {
        "source": "payable_handler",
        "path": lambda state: route_to_next_handler(state),
        "path_map": dict(_HANDLER_PATH_MAP),
    },
    {
        "source": "quotation_crud_handler",
        "path": lambda state: route_to_next_handler(state),
        "path_map": dict(_HANDLER_PATH_MAP),
    },
    {
        "source": "invoice_crud_handler",
        "path": lambda state: route_to_next_handler(state),
        "path_map": dict(_HANDLER_PATH_MAP),
    },
    {
        "source": "receipt_crud_handler",
        "path": lambda state: route_to_next_handler(state),
        "path_map": dict(_HANDLER_PATH_MAP),
    }
]

def route_to_next_handler(state: FinanceAgentState):
    print(f"  [DEBUG] route_to_next_handler called")
    # Use dict-style access for TypedDict
    next_handlers = state.get("next_handlers")
    index = state.get("index", 0)
    print(f"  [DEBUG] next_handlers: {next_handlers}")
    print(f"  [DEBUG] index: {index}")

    # No handlers planned - go to final response
    if not next_handlers:
        print(f"  [DEBUG] No next_handlers found, routing to 'final_response_node'")
        return "final_response_node"

    # All handlers executed - go to final response
    if index >= len(next_handlers):
        print(f"  [DEBUG] Index {index} >= len({len(next_handlers)}), all handlers complete, routing to 'final_response_node'")
        return "final_response_node"

    # Route to next handler in sequence
    next_handler = next_handlers[index]
    print(f"  [DEBUG] Routing to handler: {next_handler}")
    return next_handler