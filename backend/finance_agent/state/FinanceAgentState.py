from typing import Annotated, Optional, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages


class FinanceAgentState(TypedDict, total=False):
    """LangGraph state for the finance agent flow.

    Uses TypedDict (not BaseModel) because LangGraph's state coercion
    and the ``add_messages`` reducer require it when langchain-core
    message types are Pydantic-v1 models.
    """

    # User context (input only)
    user_input: str
    agent_type: Optional[str]

    # Planning/routing fields (ephemeral workflow state)
    intents: Optional[list[str]]
    next_handlers: Optional[list[str]]
    index: int  # Current index for processing next_handlers

    # Extraction & validation
    extracted_info: Optional[dict]  # Accumulated extracted data across turns
    missing_fields: Optional[list[str]]  # List of fields still needed

    # Control flags (workflow coordination)
    human_clarification_flag: bool  # Flag to indicate if human clarification is needed
    validation_passed: Optional[bool]  # Validation status from handlers

    # Response fields (final output only)
    quotation_response: Optional[dict]  # Formatted response for frontend
    handler_result: Optional[dict]  # Result from handler execution
    finance_flow_output: Optional[str]  # Validated output extracted from handler_result

    # Messages (LangGraph communication)
    messages: Annotated[list[AnyMessage], add_messages]

f"""
uuid -> db sql table: flow_table -> logs: summary provided by PreOrchestractorLogger

framework comes with state management? 
"""

# http long polling -> pull per minute 

# to do list

# ui - main_agent  - sub_agent1 (task1: %50)
#              \ - sub_agent2 (task2: %50)