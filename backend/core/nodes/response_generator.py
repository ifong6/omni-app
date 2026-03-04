from pydantic import BaseModel, Field
from ..state.agent_orchestrator_state import AgentOrchestratorState
from util_services.llm_wrapper import invoke_llm
from ..services.language import get_response_language, get_knowledge_language_instruction

class ResponseGeneratorOutput(BaseModel):
    final_message: str = Field(
        description="The conversational, empathetic, and professional message to show to the user."
    )

RESPONSE_SYSTEM_PROMPT = """
You are the **Conversational Voice** of a highly intelligent, empathetic company assistant.
Your job is to read the system state and formulate a natural, human-like reply to the user.

**System State:**
- User Input: {user_input}
- Response Language: {language_instruction}
- Detected Intents: {intents}
- Validation Needs Clarification: {needs_clarification}
- Missing Fields to ask for: {missing_fields}
- Raw Agent Responses (if any): {agent_responses}

**Guidelines:**
1. **If 'needs_clarification' is True:** Do NOT sound like a robot. Warmly ask the user to provide the {missing_fields}. (e.g., "I'd love to help with that job order! Could you just provide the client ID?")
2. **If intent is GREETING:** Give a warm, confident welcome and clearly state Finance/HR support.
   - Preferred English style: "Hello there! I am here to help you with Finance or HR tasks."
   - Preferred Traditional Chinese style: "您好！我在這裡協助您處理財務或人事相關工作。"
   - Preferred Simplified Chinese style: "您好！我在这里协助您处理财务或人事相关工作。"
   - Keep greeting concise (1-2 sentences), positive, and actionable.
3. **If intent is FINANCE_TASK_OPTIONS or HR_TASK_OPTIONS:** Dynamically list a few key capabilities in a friendly, conversational way. Do not output a rigid numbered menu unless asked.
4. **If Agents executed successfully:** Read the {agent_responses} and summarize the outcome clearly and politely to the user.
5. **If routing succeeded but worker flow is missing:** If agent responses contain errors like "No flow found for <agent>",
   explain that the orchestrator routed correctly but no subagent is currently assigned, and suggest next actions.

Output strictly using the ResponseGeneratorOutput schema.
"""

def response_generator_node(state: AgentOrchestratorState):
    """
    Formats the final response in the user's preferred language.

    Contract:
    - Reads: user_input, intents, agent_responses_summary, routed_agents, no_subagent_needed, needs_clarification, clarification_questions
    - Writes: final_response (dict with status, messages, flag)
    - Routes to: END (static edge)
    """
    try:
        print("[invoke][node][response_generator_node]")
        # Extract data from state to feed into the prompt
        agent_responses_str = str(state.agent_responses_summary) if state.agent_responses_summary else "None"
        missing_fields_str = ", ".join(state.missing_fields) if state.missing_fields else "None"
        intents_str = ", ".join(state.intents) if state.intents else "None"

        prompt = RESPONSE_SYSTEM_PROMPT.format(
            user_input=state.user_input,
            language_instruction=get_knowledge_language_instruction(get_response_language(state.user_input)),
            intents=intents_str,
            needs_clarification=state.needs_clarification,
            missing_fields=missing_fields_str,
            agent_responses=agent_responses_str
        )

        parsed_response = invoke_llm(prompt, ResponseGeneratorOutput)
        print(f"  [DEBUG] Generated Final Response: {parsed_response.final_message}")

        # Determine final status for the API contract
        status = "interrupt" if state.needs_clarification else "success"
        if "ERROR" in agent_responses_str:
            status = "error"

        return {
            "final_response": {
                "status": status,
                "messages": parsed_response.final_message,
                "flag": {
                    "routed_agents": state.routed_agents,
                    "no_subagent_needed": state.no_subagent_needed,
                },
            }
        }

    except Exception as e:
        print(f"[error][node][response_generator_node] {str(e)}")
        return {
            "final_response": {
                "status": "error",
                "messages": "I encountered an error trying to format my response. Please try again.",
                "flag": {
                    "routed_agents": state.routed_agents,
                    "no_subagent_needed": state.no_subagent_needed,
                },
            }
        }
