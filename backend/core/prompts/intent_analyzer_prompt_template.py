from pathlib import Path
from pydantic import BaseModel

class IntentClassifierOutput(BaseModel):
    intents: list[str]
    messages: str
    continues_pending_step: bool = False

# Prompt text moved to backend/config/omni-staged.yaml -> prompts.core.intent_analyzer
