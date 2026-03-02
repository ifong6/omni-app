from app.finance_agent.agent_config.FinanceAgentState import FinanceAgentState
from app.finance_agent.agent_config.intent_field_mapping import get_field_display_name
from langgraph.types import interrupt

def clarifier_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][clarifier_node]")

    # Build clarification message based on missing fields and what's already extracted
    messages = build_clarification_message(
        missing_fields=state.missing_fields,
        already_provided=state.extracted_info
    )

    print(f"  [DEBUG] Clarification messages: {messages}")

    # Interrupt and wait for user response
    return interrupt({
        "messages": messages
    })

# ----------------------------------------------- #
#               HELPER FUNCTION                   #
# ----------------------------------------------- #
def build_clarification_message(
    missing_fields: list[str],
    already_provided: dict = None
) -> str:
    messages = ""

    # Show what we already have (if any)
    if already_provided and len(already_provided) > 0:
        provided_lines = [
            f"✓ {get_field_display_name(k)}: {v}"
            for k, v in already_provided.items()
        ]
        provided_text = "\n".join(provided_lines)
        messages = f"Great! I have:\n{provided_text}\n\n"

    # Show what we still need
    missing_lines = [
        f"• {get_field_display_name(f)}"
        for f in missing_fields
    ]
    missing_text = "\n".join(missing_lines)

    messages += f"I still need the following information:\n{missing_text}\n\nPlease provide these details."

    return messages