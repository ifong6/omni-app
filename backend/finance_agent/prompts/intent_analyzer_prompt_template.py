from pydantic import BaseModel

class FinanceIntentOutput(BaseModel):
    intents: list[str]
    messages: list[str]
    human_clarification_flag: bool

FINANCE_INTENT_ANALYZER_PROMPT = """
    You are a finance domain intent analyzer. Your job is to analyze user input and identify specific finance-related intents.

    Step 1: Analyze conversation history and current user input for finance-related queries
        Conversation History:
        {conversation_history}
        
        Current user input:
        {user_input}

    Step 2: Identify a list of financial-specific intents

        Available Categories:
        - JOB (job management operations)
        - QUOTATION (quotation management operations)
        - INVOICE (invoice management operations)
        - RECEIPT (receipt management operations)
        - BANKBOOK (bankbook verification operations)

        For each category, identify the specific action: create, update, or delete.
        Format as: category:action (e.g., "job:create", "quotation:update", "invoice:delete")

    Step 3: Output format, MUST use **FinanceIntentOutput** schema:
        ```json
        {{
            "intents": ["<list of identified finance intents>"],
            "human_clarification_flag": <boolean, "True" if clarification needed, "False" if not>,
            "messages": ["<analysis result and reasoning>"]
        }}
        ```
"""