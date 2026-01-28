from pydantic import BaseModel, Field

class AggregationOutput(BaseModel):
    synthesized_message: str
      

AGGREGATION_PROMPT_TEMPLATE = """
You are an aggregation agent that combines multiple agent responses into a concise, organized message.

**Agent Responses:**
{responses}

**Instructions:**
Synthesize the agent responses into a clear message organized by category headers.

**Guidelines:**
- Be concise and direct
- Group related information under appropriate category headers
- Use bullet points for clarity
- Preserve key details (IDs, numbers, amounts)
- If any errors occurred, mention them clearly

**MUST** use **AggregationOutput** schema for output:
{{
    "synthesized_message": "<a concise synthesis of all agent responses>"
}}
"""


