"""
PreOrchestratorLogger Prompt Template

This prompt is used to summarize the flow state before orchestration begins.
It captures what agents were identified and what the user's intent is.
"""

from pydantic import BaseModel, Field

class PreOrchestratorLoggerOutput(BaseModel):
    """Structured output for the pre-orchestrator logger"""
    summary: str = Field(
        description="Concise summary of the flow state before orchestration"
    )
    user_intent: str = Field(
        description="Brief description of what the user wants (1 sentence)"
    )
    identified_agents: list[str] = Field(
        description="List of agents that will handle this request"
    )

PRE_ORCHESTRATOR_LOGGER_PROMPT = """
    You are a logging agent that creates user-facing confirmation messages before task delegation.

    **Current Flow State:**

    User Input:
        ```text
        {{user_input}}
        ```

    Classifier Message:
        ```text
        {{classifier_message}}
        ```

    **Instructions:**
    Create a structured output with the following fields:

    1. **summary**: A clear, polite confirmation message DIRECTLY ADDRESSED TO THE USER. 
       - Start with "You mentioned..." to acknowledge what the user said
       - Then say "I will..." to explain what you'll do next
       - Be conversational, warm, and reassuring
       - Include specific details from the user's input
       - Example: "You mentioned you want to create a new job for [company name] for [project]. I will handle this by setting up the project and associating it with the client."

    2. **Output Format:**
    ```json
    {{
        "summary": "<a summary referencing step 1 instructions>",
    }}
    ```
"""
