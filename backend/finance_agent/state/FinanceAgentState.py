from typing import Annotated, Optional
from pydantic import BaseModel, Field
from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages


class FinanceAgentState(BaseModel):
    """LangGraph state for the finance agent flow."""

    # User context (input only)
    user_input: str = ""
    agent_type: Optional[str] = None

    # Planning/routing fields (ephemeral workflow state)
    intents: Optional[list[str]] = None
    next_handlers: Optional[list[str]] = None
    index: int = 0

    # Template field resolution
    template_fields: Optional[dict] = None

    # Extraction & validation
    extracted_info: Optional[dict] = None
    missing_fields: Optional[list[str]] = None

    # Control flags (workflow coordination)
    human_clarification_flag: bool = False
    validation_passed: Optional[bool] = None

    # Response fields (final output only)
    quotation_response: Optional[dict] = None
    handler_result: Optional[dict] = None
    finance_flow_output: Optional[str] = None

    # Messages (LangGraph communication)
    messages: Annotated[list[AnyMessage], add_messages] = Field(default_factory=list)

    model_config = {"arbitrary_types_allowed": True}
