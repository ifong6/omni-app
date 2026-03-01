from pydantic import BaseModel
from typing import Annotated, Optional
from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages

class FinanceAgentState(BaseModel):
    # User context (input only)
    user_input: Optional[str] = None
    agent_type: Optional[str] = None  # Agent type from routing

    # Planning/routing fields (ephemeral workflow state)
    intents: Optional[list[str]] = None
    next_handlers: Optional[list[str]] = None
    index: int = 0  # Current index for processing next_handlers

    # ----- NEW CODE: Add back extracted_info field -----
    extracted_info: Optional[dict] = None  # Accumulated extracted data across turns
    missing_fields: Optional[list[str]] = None  # List of fields still needed
    # ----- END NEW CODE -----

    # Control flags (workflow coordination)
    human_clarification_flag: bool = False  # Flag to indicate if human clarification is needed
    # ----- NEW CODE: Add validation_passed field (Critical Fix #1) -----
    validation_passed: Optional[bool] = None  # Validation status from handlers
    # ----- END NEW CODE -----

    # Response fields (final output only)
    quotation_response: Optional[dict] = None  # Formatted response for frontend
    handler_result: Optional[dict] = None  # Result from handler execution (e.g., job creation)
    finance_flow_output: Optional[str] = None  # Validated output extracted from handler_result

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