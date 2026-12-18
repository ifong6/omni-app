"""Prompt for composing the clarification message shown when required fields are missing.

Persona matches invoke_react_agent.py: a proactive finance assistant with a warm, human tone.
The LLM turns the raw extracted/missing field data into ONE compact chat message.
"""

from pydantic import BaseModel, Field


class ClarificationMessage(BaseModel):
    message: str = Field(
        description="The single chat message asking the user for the missing details"
    )


# Prompt text moved to backend/config/omni-staged.yaml -> prompts.finance.clarifier
