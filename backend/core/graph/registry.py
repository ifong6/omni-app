from langgraph.constants import END
from ..nodes.agent_classifier import agent_classifier_node
from ..nodes.intent_analyzer import intent_analyzer_node
from ..nodes.orchestrator_agent import orchestrator_agent_node
from ..nodes.planning_agent import planning_agent_node
from ..nodes.response_generator import response_generator_node
from ..nodes.validator import validator_node
from ..nodes.knowledge_agent import knowledge_agent_node
from ..nodes.html_metadata_pipeline import (
    html_metadata_extract_node,
    html_metadata_clean_customer_node,
    html_metadata_critique_node,
)

AGENT_NODES = {
    "intent_analyzer": intent_analyzer_node,
    "agent_classifier": agent_classifier_node,

    #---------- Agent Nodes ----------
    "knowledge_agent": knowledge_agent_node,

    #---------- HTML Metadata Pipeline (Priority 1) ----------
    # AGENT 1: extract information / format (includes customer data)
    "html_metadata_extract": html_metadata_extract_node,
    # Step 2: clean customer data (anything relating to the customer is cleared)
    "html_metadata_clean_customer": html_metadata_clean_customer_node,
    # LLM Node 2: compare & critique (including metadata completeness)
    "html_metadata_critique": html_metadata_critique_node,

    #---------- New Modules ----------
    "planning_agent": planning_agent_node,
    "response_generator": response_generator_node,

    "validator": validator_node,

    #---------- Orchestrator Flow ----------
    "orchestrator_agent": orchestrator_agent_node,
}

STATIC_EDGES = [
    # Main pipeline: classifier → planner → orchestrator → validator → response
    ("agent_classifier", "planning_agent"),
    ("planning_agent", "orchestrator_agent"),
    ("orchestrator_agent", "validator"),
    ("validator", "response_generator"),

    # Knowledge agent → response generator
    ("knowledge_agent", "response_generator"),

    # Final response
    ("response_generator", END),
]

CONDITIONAL_EDGES = [
    {
        "source": "intent_analyzer",
        "path": lambda state: intent_to_next_node_routing(state),
        "path_map": {
            "agent_classifier": "agent_classifier",
            "response_generator": "response_generator",
        }
    }
]

def intent_to_next_node_routing(state) -> str:
    """Routes from intent_analyzer based on detected intents.

    Precedence (action > knowledge > fallback):
      1. Action intents (CALL_FINANCE_AGENT / CALL_HR_AGENT) → agent_classifier.
         Always wins so a misclassified "create a new job" + KNOWLEDGE_QUERY pair
         still reaches the finance/HR pipeline.
      2. KNOWLEDGE_QUERY → response_generator (graceful fallback; the dedicated
         knowledge_agent module is not implemented yet — keep the response
         layer's LLM in charge until it lands).
      3. Everything else (greetings, farewells, unclear) → response_generator.
    """
    intents = state.intents

    if "CALL_FINANCE_AGENT" in intents or "CALL_HR_AGENT" in intents:
        return "agent_classifier"

    return "response_generator"
