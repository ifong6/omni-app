from app.finance_agent.state.FinanceAgentState import FinanceAgentState
from app.llm.invoke_openai_llm import invoke_openai_llm
from app.finance_agent.prompts.planning_prompt_template import PLANNING_PROMPT_TEMPLATE, PlannerOutput

def planner_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][planner_node]")
    print(f"  [DEBUG] Current intents: {state.get('intents')}")
    print(f"  [DEBUG] Current index: {state.get('index', 0)}")

    # Plan handlers based on intents
    system_prompt = PLANNING_PROMPT_TEMPLATE.format(intents=state.get("intents"))
    parsed_response = invoke_openai_llm(system_prompt, PlannerOutput)

    # Access as Pydantic model attributes
    print(f"  [DEBUG] Planner returned next_handlers: {parsed_response.next_handlers}")
    print(f"  [DEBUG] Type: {type(parsed_response.next_handlers)}")

    return {
        "next_handlers": parsed_response.next_handlers
    }