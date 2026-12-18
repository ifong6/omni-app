from pydantic import BaseModel, Field
from ..state.agent_orchestrator_state import AgentOrchestratorState
from util_services.llm_wrapper import invoke_llm, workflow_model
from util_services.prompt_registry import get_prompt

class PlanningOutput(BaseModel):
    plan_steps: list[str] = Field(
        description="A clear, step-by-step sequence of actions the agents need to take."
    )
    is_complex_task: bool = Field(
        description="True if the request requires multiple steps or cross-agent collaboration."
    )
    missing_prerequisites: list[str] = Field(
        default_factory=list,
        description="If the user asks for a task but clearly hasn't provided base info, list it here."
    )

# Prompt text moved to backend/config/omni-staged.yaml -> prompts.core.planning_agent

def planning_agent_node(state: AgentOrchestratorState):
    """
    Breaks down complex tasks into actionable steps.

    Contract:
    - Reads: user_input, intents, identified_agents
    - Writes: plan_steps, is_complex_task, missing_prerequisites
    - Routes to: orchestrator_agent (static edge)
    """
    try:
        print("[invoke][node][planning_agent_node]")
        # If no agents were identified and it's just a greeting, skip deep planning
        if not state.identified_agents and "GREETING" in state.intents:
            return {
                "messages": [{"role": "assistant", "content": "Plan: Greet the user."}]
            }

        # No LLM call: the worker agents plan their own steps (the finance agent
        # has its own intent analysis, field checks and clarifier). The old LLM
        # plan was never executed, cost ~2 s per message, and its guessed
        # "missing prerequisites" (e.g. "user identity") leaked into the final
        # reply via missing_fields. Kept as a node so the graph shape is unchanged.
        return {"missing_fields": []}

    except Exception as e:
        print(f"[error][node][planning_agent_node] {str(e)}")
        return {"messages": [{"role": "assistant", "content": "Plan: Execute agents sequentially."}]}
