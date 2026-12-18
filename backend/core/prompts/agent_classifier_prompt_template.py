from pydantic import BaseModel


class AgentClassifierOutput(BaseModel):
    identified_agents: list[str]
    classifier_msg: str


# Prompt text moved to backend/config/omni-staged.yaml -> prompts.core.agent_classifier
