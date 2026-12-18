from pydantic import BaseModel, Field
from typing import Literal


class AgentDecision(BaseModel):
    """Structured output for the reasoning LLM.

    The LLM either calls a tool or returns a final answer.
    """

    action: Literal["tool_call", "final_answer"]
    thought: str
    tool_name: str | None = None
    tool_input: str | dict | list | None = Field(
        default=None,
        description=(
            "Argument for the tool, matching its documented input format. "
            "For a tool that takes a SINGLE value, put the raw value as a plain "
            "string (e.g. 美高梅-頂燈支架計算). For a tool that takes MULTIPLE named "
            "parameters, put a JSON object "
            '(e.g. {"job_no": "JCP-25-01-1", "is_revision": false}). '
            "For a tool that takes a BATCH of items, put a JSON array of objects "
            '(e.g. [{"job_type": "design", "job_title": "美高梅-頂燈支架計算"}]).'
        ),
    )
    answer: str | None = None
