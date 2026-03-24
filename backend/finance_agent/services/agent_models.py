from pydantic import BaseModel
from typing import Literal


class AgentDecision(BaseModel):
    """Structured output for the reasoning LLM.

    The LLM either calls a tool or returns a final answer.
    """

    action: Literal["tool_call", "final_answer"]
    thought: str
    tool_name: str | None = None
    tool_input: str | None = None
    answer: str | None = None
