from langgraph.constants import END
from ..core_nodes.agent_classifier import agent_classifier_node
from ..core_nodes.intent_analyzer import intent_analyzer_node
from ..core_nodes.orchestrator_agent import orchestrator_agent_node
from ..core_nodes.aggregation_agent import aggregation_agent_node
from ..core_nodes.validator import validator_node
# from ..msg_nodes.greetings_agent import greetings_agent_node
from ..msg_nodes.finance_task_options import finance_task_options_node
from ..msg_nodes.hr_task_options import hr_task_options_node

AGENT_NODES = {
    "intent_analyzer": intent_analyzer_node,
    "agent_classifier": agent_classifier_node,
    
    #---------- Agent Nodes ----------
    # "greetings_agent": greetings_agent_node,
    "finance_task_options": finance_task_options_node,
    "hr_task_options": hr_task_options_node,
    
    "validator": validator_node,
    
    # ---------- Clarification Handler ----------
    # "clarifier": clarifier_node,
    # "clarification_feedback_handler": clarification_feedback_handler_node,
    
    #---------- Orchestrator Flow ----------
    "orchestrator_agent": orchestrator_agent_node,
    "aggregation_agent": aggregation_agent_node,
}

STATIC_EDGES = [
    # ("clarifier", "clarification_feedback_handler"),
    # ("clarifier", "intent_analyzer"),
    ("agent_classifier", "orchestrator_agent"),
    ("orchestrator_agent", "aggregation_agent"),
    ("aggregation_agent", END),
    ("finance_task_options", END),
    ("hr_task_options", END),
]

CONDITIONAL_EDGES = [
    {
        "source": "intent_analyzer",
        "path": lambda state: intent_to_next_node_routing(state),
        "path_map": {
            "finance_task_options": "finance_task_options",
            "hr_task_options": "hr_task_options",
            "agent_classifier": "agent_classifier",
            "end": END,
        }
    }
]

def intent_to_next_node_routing(state) -> str:
    """Routes from intent_analyzer based on detected intents."""
    if "FINANCE_TASK_OPTIONS" in state.intents:
        return "finance_task_options"
    elif "HR_TASK_OPTIONS" in state.intents:
        return "hr_task_options"
    elif "CALL_HR_AGENT" in state.intents:
        return "agent_classifier"
    elif "CALL_FINANCE_AGENT" in state.intents:
        return "agent_classifier"

    return "end"

