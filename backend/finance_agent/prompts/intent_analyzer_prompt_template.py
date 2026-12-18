from pydantic import BaseModel

class FinanceIntentOutput(BaseModel):
    # Order matters: the model writes its reasoning BEFORE it commits to the intents.
    messages: list[str]
    human_clarification_flag: bool
    intents: list[str]

# Prompt text moved to backend/config/omni-staged.yaml -> prompts.finance.intent_analyzer