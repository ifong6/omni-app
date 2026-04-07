from typing import Annotated, Optional, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages

class FinanceAgentState(TypedDict, total=False):
    # User context (input only)
    user_input: str
    agent_type: Optional[str]

    # Planning/routing fields (ephemeral workflow state)
    intents: Optional[list[str]]
    next_handlers: Optional[list[str]]
    index: int

    # Template field resolution
    template_fields: Optional[dict]

    # Extraction & validation
    extracted_info: Optional[dict]
    missing_fields: Optional[list[str]]

    # Template filling result (added for V3 template integration)
    filled_template: Optional[dict]

    # Control flags (workflow coordination)
    human_clarification_flag: bool
    validation_passed: Optional[bool]

    # Response fields (final output only)
    quotation_response: Optional[dict]
    handler_result: Optional[dict]
    finance_flow_output: Optional[str]

    # Messages (LangGraph communication)
    messages: Annotated[list[AnyMessage], add_messages]
