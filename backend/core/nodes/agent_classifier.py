from ..state.agent_orchestrator_state import AgentOrchestratorState
from ..prompts.agent_classifier_prompt_template import AgentClassifierOutput
from util_services.prompt_registry import get_prompt, load_config, trace
from util_services.llm_wrapper import invoke_llm, workflow_model
from util_services import progress

def agent_classifier_node(state: AgentOrchestratorState):
    """
    Identifies which specialized subagents should handle the request.

    Contract:
    - Reads: user_input, intents
    - Writes: identified_agents, classifier_msg
    - Routes to: planning_agent (static edge)
    """
    progress.step(state.session_id, "node:agent_classifier")
    try:
        print("[invoke][node][agent_classifier_node]")
        # Deterministic first: omni-staged.yaml intents[].routes_to already says
        # which agent runs each action intent (CALL_FINANCE_AGENT -> finance_agent).
        # The LLM is only asked when an intent has no mapping.
        routes = {i.id: i.routes_to for i in load_config().intents if i.routes_to}
        mapped = list(dict.fromkeys(routes[i] for i in state.intents if i in routes))
        if mapped:
            trace("core.agents", intents=state.intents, agents=mapped, source="routes_to")
            return {
                "identified_agents": mapped,
                "classifier_msg": f"routes_to: {', '.join(mapped)}",
            }

        prompt = get_prompt("core.agent_classifier", 
            user_intents=", ".join(state.intents)
        )
        parsed_response = invoke_llm(prompt, AgentClassifierOutput, llm_model=workflow_model())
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
