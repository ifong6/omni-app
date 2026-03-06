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
    print("[AGENT ORCHESTRATOR_INVOKE][agent_classifier_node]")

    prompt = CLASSIFIER_SYSTEM_PROMPT.format(
        user_intents=", ".join(state.intents)
    )

    parsed_response = invoke_llm(prompt, AgentClassifierOutput)

    try:
        print(f"  [DEBUG] Identified agents: {parsed_response.identified_agents}")
        print(f"  [DEBUG] Classifier message: {parsed_response.classifier_msg}")
        
        return {
            "identified_agents": parsed_response.identified_agents or [],
            "classifier_msg": parsed_response.classifier_msg or ""
        }

    except Exception as e:
        error_msg = f"  [ERROR] agent_classifier_node: {str(e)}"
        print(error_msg)

        return {
            "identified_agents": [],
            "classifier_msg": error_msg,
        }
    
  
    
