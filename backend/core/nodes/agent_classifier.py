from ..state.agent_orchestrator_state import AgentOrchestratorState
from ..prompts.agent_classifier_prompt_template import CLASSIFIER_SYSTEM_PROMPT, AgentClassifierOutput
from util_services.llm_wrapper import invoke_llm

def agent_classifier_node(state: AgentOrchestratorState):
    """
    Identifies which specialized subagents should handle the request.

    Contract:
    - Reads: user_input, intents
    - Writes: identified_agents, classifier_msg
    - Routes to: planning_agent (static edge)
    """
    try:
        print("[invoke][node][agent_classifier_node]")
        prompt = CLASSIFIER_SYSTEM_PROMPT.format(
            user_intents=", ".join(state.intents)
        )
        parsed_response = invoke_llm(prompt, AgentClassifierOutput)
        print(f"  [DEBUG] Identified agents: {parsed_response.identified_agents}")
        print(f"  [DEBUG] Classifier message: {parsed_response.classifier_msg}")

        return {
            "identified_agents": parsed_response.identified_agents or [],
            "classifier_msg": parsed_response.classifier_msg or ""
        }

    except Exception as e:
        print(f"[error][node][agent_classifier_node] {str(e)}")
        error_msg = f"agent_classifier_node failed: {str(e)}"
        print(error_msg)

        return {
            "identified_agents": [],
            "classifier_msg": error_msg,
        }
