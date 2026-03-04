from pydantic import BaseModel, Field
from ..state.agent_orchestrator_state import AgentOrchestratorState
from util_services.llm_wrapper import invoke_llm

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

PLANNER_SYSTEM_PROMPT = """
You are the **Task Planner** for a company's multi-agent system.
Your job is to create a logical execution plan based on the user's request and the agents assigned to the task.

**Context:**
- User Input: {user_input}
- Detected Intents: {intents}
- Assigned Agents: {identified_agents}

**Rules:**
1. Break the task down into clear, sequential steps.
2. If it's a simple greeting or inquiry, the plan is just "Respond to user."
3. Identify if any obvious prerequisites are missing before execution even begins.

Output your plan strictly adhering to the PlanningOutput schema.
"""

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

        prompt = PLANNER_SYSTEM_PROMPT.format(
            user_input=state.user_input,
            intents=", ".join(state.intents),
            identified_agents=", ".join(state.identified_agents)
        )
        parsed_response = invoke_llm(prompt, PlanningOutput)
        print(f"  [DEBUG] Generated Plan: {parsed_response.plan_steps}")

        return {
            "messages": [{"role": "assistant", "content": f"Execution Plan: {parsed_response.plan_steps}"}],
            "missing_fields": parsed_response.missing_prerequisites
        }

    except Exception as e:
        print(f"[error][node][planning_agent_node] {str(e)}")
        return {"messages": [{"role": "assistant", "content": "Plan: Execute agents sequentially."}]}
