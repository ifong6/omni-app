from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.prompts.intent_analyzer_prompt_template import FINANCE_INTENT_ANALYZER_PROMPT, FinanceIntentOutput
from util_services.llm_wrapper import invoke_llm


def intent_analyzer_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][intent_analyzer_node]")

    # Use dict-style access for TypedDict
    intents = state.get("intents")
    user_input = state.get("user_input", "")
    messages = state.get("messages", [])

    # If intents pre-set (e.g. from direct API call), skip LLM classification
    if intents:
        new_messages = [{"type": "human", "content": user_input}]
        return {
            "intents": intents,
            "messages": new_messages,
            "human_clarification_flag": False,
        }

    # Append the current user input to messages for this turn
    new_messages = [{"type": "human", "content": user_input}]

    # Format conversation history - Style A (Verbose)
    if messages and len(messages) > 0:
        formatted_messages = []
        for msg in messages:
            # Handle both dict and Message object formats
            if isinstance(msg, dict):
                role = "Human" if msg.get('type') == 'human' else "AI"
                content = msg.get('content', '')
            else:
                # Message object (AIMessage, HumanMessage, etc.)
                role = "Human" if msg.type == 'human' else "AI"
                content = msg.content
            formatted_messages.append(f"{role}: {content}")
        conversation_history = "Conversation History:\n" + "\n".join(formatted_messages)
    else:
        conversation_history = "Conversation History:\n(No previous messages)"

    system_prompt = FINANCE_INTENT_ANALYZER_PROMPT.format(
        user_input=user_input,
        conversation_history=conversation_history
    )
    parsed_response = invoke_llm(system_prompt, FinanceIntentOutput)

    try:
        # parsed_response is a Pydantic object from invoke_llm
        print(f"[DEBUG] parsed_response type: {type(parsed_response)}")
        print(f"[DEBUG] parsed_response: {parsed_response}")

        intents = parsed_response.intents
        llm_result_msg = parsed_response.messages[-1] if parsed_response.messages else "Intent analysis completed"
        human_clarification_flag = parsed_response.human_clarification_flag

        print(f"[DEBUG] Extracted intents: {intents}")

        # Append AI response to messages
        new_messages.append({"type": "ai", "content": llm_result_msg})

        return {
            "intents": intents,
            "messages": new_messages,
            "human_clarification_flag": human_clarification_flag
        }

    except Exception as e:
        print(f"[HANDLER_ERROR][finance_intent_analyzer_node]: {str(e)}")
        return {
            "intents": [],
            "messages": [{"type": "ai", "content": f"Error: {str(e)}"}],
            "human_clarification_flag": False
        }

