from ..config.MainFlowState import MainFlowState
from ..prompts.agent_classifier_prompt_template import CLASSIFIER_SYSTEM_PROMPT, AgentClassifierOutput
# TODO: implement invoke_openai_llm in utils or create llm module
# from app.llm.invoke_openai_llm import invoke_openai_llm

def agent_classifier_node(state: MainFlowState):
    print("[MAIN FLOW_INVOKE][agent_classifier_node]")

    prompt = CLASSIFIER_SYSTEM_PROMPT.format(
        user_intents=", ".join(state.intents)
    )

    parsed_response = invoke_openai_llm(prompt, AgentClassifierOutput)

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
    
  
    