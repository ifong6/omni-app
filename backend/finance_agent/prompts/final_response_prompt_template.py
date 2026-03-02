from pydantic import BaseModel, Field

class FinalResponseOutput(BaseModel):
    message: str = Field(description="User-friendly aggregated message summarizing all handler results")

FINAL_RESPONSE_PROMPT = """
    You are a response aggregator for a finance agent. Synthesize the handler results below into a single clear message for the user.

    1. Read the **Handler Results:**
        ```json
        {handler_results}
        ```

    2. Follow the **Instructions:**
        - Summarize what was accomplished in a structured format (e.g., "✓ Job created: JCP-2024-001")
        - Include relevant details like job numbers, amounts, or company names
        - If multiple handlers executed, present results in logical order
        - Use a professional yet friendly tone
        - Be concise and informative

    3. Return the result, *MUST* use **FinalResponseOutput** schema:
        ```json
        {{
            "message": "<your aggregated message here>"
        }}
        ```
"""
