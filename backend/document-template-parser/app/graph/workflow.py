from langgraph.graph import StateGraph, START, END
from app.graph.state import DocumentState
from app.graph.nodes.extractor import extractor_node
from app.graph.nodes.classifier import classifier_node
from app.graph.nodes.chunker import chunker_node
from app.graph.nodes.templaters import header_templater_node, body_templater_node, footer_templater_node
from app.graph.nodes.assembler import assembler_node
from app.graph.nodes.validator import validator_node, fixer_node


# ── Conditional routing after validation ──────────────────────
def route_after_validation(state: DocumentState) -> str:
    """Route to fixer if errors exist, otherwise finish."""
    if state.get("errors"):
        return "fixer_node"
    return END


# ────────────────────────────────────────── #
#            Graph construction 
# ────────────────────────────────────────── #
builder = StateGraph(DocumentState)

# Register nodes
builder.add_node("extractor_node", extractor_node)
builder.add_node("classifier_node", classifier_node)
builder.add_node("chunker_node", chunker_node)
builder.add_node("header_templater_node", header_templater_node)
builder.add_node("body_templater_node", body_templater_node)
builder.add_node("footer_templater_node", footer_templater_node)
builder.add_node("assembler_node", assembler_node)
builder.add_node("validator_node", validator_node)
builder.add_node("fixer_node", fixer_node)

# Sequential edges
builder.add_edge(START, "extractor_node")
builder.add_edge("extractor_node", "classifier_node")
builder.add_edge("classifier_node", "chunker_node")
# Parallel fan-out: chunker -> 3 templaters simultaneously
builder.add_edge("chunker_node", "header_templater_node")
builder.add_edge("chunker_node", "body_templater_node")
builder.add_edge("chunker_node", "footer_templater_node")
# Parallel fan-in: 3 templaters -> assembler
builder.add_edge(
    ["header_templater_node", "body_templater_node", "footer_templater_node"],
    "assembler_node",
)

# Assembly -> validation
builder.add_edge("assembler_node", "validator_node")

# Conditional: validator -> fixer (self-correction loop) or END
builder.add_conditional_edges(
    "validator_node",
    route_after_validation,
    {
        "fixer_node": "fixer_node",
        END: END,
    },
)

# Fixer loops back to validator for re-check
builder.add_edge("fixer_node", "validator_node")

# Compile
graph = builder.compile()
