from ..state.agent_orchestrator_state import AgentOrchestratorState
from ..prompts.intent_analyzer_prompt_template import INTENT_ANALYZER_PROMPT_TEMPLATE, IntentClassifierOutput
from util_services.llm_wrapper import invoke_llm


def intent_analyzer_node(state: AgentOrchestratorState):
    """
    Entry point that classifies user intent from natural language input.

    Contract:
    - Reads: user_input
    - Writes: intents, messages, [early exit: final_response, routed_agents, no_subagent_needed]
    - Routes to: knowledge_agent | agent_classifier | response_generator
    """
    print("[AGENT ORCHESTRATOR_INVOKE][intent_analyzer_node]")

    print(f"  [DEBUG] User input: {state.user_input}")
    
    try:
        prompt = INTENT_ANALYZER_PROMPT_TEMPLATE.format(
            user_input=state.user_input
        )

        parsed_response = invoke_llm(prompt, IntentClassifierOutput, llm_model="gpt-4o-mini")
        print(f"  [DEBUG] Detected intents: {parsed_response.intents}")
        intents = parsed_response.intents
        messages = parsed_response.messages

        if not intents or "UNCLEAR" in intents:
            intents = ["UNCLEAR"]

        # For intents that route directly to END, set final_response
        early_exit_intents = {"GREETING", "CLOSING_FAREWELL", "UNCLEAR"}
        if early_exit_intents.intersection(intents) and not {"CALL_FINANCE_AGENT", "CALL_HR_AGENT", "FINANCE_TASK_OPTIONS", "HR_TASK_OPTIONS"}.intersection(intents):
            return {
                "intents": intents,
                "messages": messages,
                "routed_agents": [],
                "no_subagent_needed": True,
                "final_response": {
                    "status": "success",
                    "messages": messages,
                    "flag": {
                        "routed_agents": [],
                        "no_subagent_needed": True,
                    },
                },
            }

        return {
            "intents": intents,
            "messages": messages,
        }
    
    except Exception as e:
        print(f"  [ERROR] intent_analyzer_node: {str(e)}")
    
        return {
            "messages": [{"type": "ai", "content": f"Error: {str(e)}"}],
        }
