from pydantic import BaseModel

# Prompt text moved to backend/config/omni-staged.yaml -> prompts.finance.planner

class PlannerOutput(BaseModel):
    next_handlers: list[str]