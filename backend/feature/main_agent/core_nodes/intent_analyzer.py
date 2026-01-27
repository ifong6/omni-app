from ..config.MainFlowState import MainFlowState
from ..prompts.intent_analyzer_prompt_template import INTENT_ANALYZER_PROMPT_TEMPLATE, IntentClassifierOutput
# TODO: implement invoke_openai_llm in utils or create llm module
# from app.llm.invoke_openai_llm import invoke_openai_llm


def intent_analyzer_node(state: MainFlowState):
    print("[MAIN FLOW_INVOKE][intent_analyzer_node]")

    print(f"  [DEBUG] User input: {state.user_input}")
    
    try:
        prompt = INTENT_ANALYZER_PROMPT_TEMPLATE.format(
            user_input=state.user_input
        )

        parsed_response = invoke_openai_llm(prompt, IntentClassifierOutput)
        print(f"  [DEBUG] Detected intents: {parsed_response.intents}")
        intents = parsed_response.intents
        messages = parsed_response.messages
        
        # If UNCLEAR intent, set final_response directly
        if "UNCLEAR" in intents:
            return {
                "final_response": {
                    "status": "unclear",
                    "messages": messages,
                }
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

