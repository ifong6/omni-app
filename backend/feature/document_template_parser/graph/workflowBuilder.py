import logging

from langgraph.graph import END, START, StateGraph

from feature.document_template_parser.graph.DocumentState import DocumentState
from feature.document_template_parser.graph.nodes.assembler import assembler_node
from feature.document_template_parser.graph.nodes.chunker import chunker_node
from feature.document_template_parser.graph.nodes.classifier import classifier_node
from feature.document_template_parser.graph.nodes.extractor import extractor_node
from feature.document_template_parser.graph.nodes.field_extractor import field_extractor_node
from feature.document_template_parser.graph.nodes.templaters import body_templater_node, footer_templater_node, header_templater_node
from feature.document_template_parser.graph.nodes.validator import fixer_node, validator_node

logger = logging.getLogger(__name__)
MAX_FIX_ATTEMPTS = 3


def _state_get(state: DocumentState, key: str, default=None):
    if isinstance(state, dict):
        return state.get(key, default)
    return getattr(state, key, default)


def route_after_validation(state: DocumentState) -> str:
    """Route to fixer if errors exist, otherwise finish."""
    validator_flag = bool(_state_get(state, "validator_flag", False))
    errors = _state_get(state, "errors", []) or []
    if not validator_flag:
        return "field_extractor_node"

    fix_attempts = int(_state_get(state, "fix_attempts", 0) or 0)
    last_fix_errors = _state_get(state, "last_fix_errors", []) or []

    if fix_attempts >= MAX_FIX_ATTEMPTS:
        logger.warning(
            "[validator-route] Max fixer attempts reached (%s). Continuing with current HTML and errors.",
            fix_attempts,
        )
        return "field_extractor_node"

    if fix_attempts > 0 and errors == last_fix_errors:
        logger.warning(
            "[validator-route] Fixer made no progress (errors unchanged). Continuing with current HTML and errors."
        )
        return "field_extractor_node"

    return "fixer_node"

# -----------------------MAIN GRAPH BUILDER----------------------- #

builder = StateGraph(DocumentState)

builder.add_node("extractor_node", extractor_node)
builder.add_node("classifier_node", classifier_node)
builder.add_node("chunker_node", chunker_node)
builder.add_node("header_templater_node", header_templater_node)
builder.add_node("body_templater_node", body_templater_node)
builder.add_node("footer_templater_node", footer_templater_node)
builder.add_node("assembler_node", assembler_node)
builder.add_node("validator_node", validator_node)
builder.add_node("fixer_node", fixer_node)
builder.add_node("field_extractor_node", field_extractor_node)

# Sequential setup
builder.add_edge(START, "extractor_node")
builder.add_edge("extractor_node", "classifier_node")
builder.add_edge("classifier_node", "chunker_node")

# Parallel templating fan-out
builder.add_edge("chunker_node", "header_templater_node")
builder.add_edge("chunker_node", "body_templater_node")
builder.add_edge("chunker_node", "footer_templater_node")

# Parallel fan-in to assembly
builder.add_edge(
    ["header_templater_node", "body_templater_node", "footer_templater_node"],
    "assembler_node",
)

builder.add_edge("assembler_node", "validator_node")

builder.add_conditional_edges(
    "validator_node",
    route_after_validation,
    {
        "fixer_node": "fixer_node",
        "field_extractor_node": "field_extractor_node",
    },
)

# Self-correction loop
builder.add_edge("fixer_node", "validator_node")

# Terminal: field extraction → END
builder.add_edge("field_extractor_node", END)

graph = builder.compile()
