from langgraph.graph import END, START, StateGraph

from app.graph.DocumentState import DocumentState
from app.graph.nodes.assembler import assembler_node
from app.graph.nodes.chunker import chunker_node
from app.graph.nodes.classifier import classifier_node
from app.graph.nodes.extractor import extractor_node
from app.graph.nodes.templaters import (
    body_templater_node,
    footer_templater_node,
    header_templater_node,
)
from app.graph.nodes.validator import fixer_node, validator_node


def _state_get(state: DocumentState, key: str, default=None):
    if isinstance(state, dict):
        return state.get(key, default)
    return getattr(state, key, default)


def route_after_validation(state: DocumentState) -> str:
    """Route to fixer if errors exist, otherwise finish."""
    errors = _state_get(state, "errors", [])
    fix_attempts = int(_state_get(state, "fix_attempts", 0) or 0)
    max_fix_attempts = int(_state_get(state, "max_fix_attempts", 3) or 3)

    if errors and fix_attempts < max_fix_attempts:
        return "fixer_node"
    return END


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
        END: END,
    },
)

# Self-correction loop
builder.add_edge("fixer_node", "validator_node")

graph = builder.compile()
