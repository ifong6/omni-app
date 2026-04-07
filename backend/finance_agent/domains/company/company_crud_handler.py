from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.domains.company.company_crud_tools import company_crud_tools
from finance_agent.services.invoke_react_agent import invoke_react_agent

def company_crud_handler_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][company_crud_handler_node]")

    try:
        # Execute the React agent
        response = invoke_react_agent(tools=company_crud_tools, user_input=state.get("user_input", ""))
        print("response: ", response)

        # Return raw agent response with 'output' key (matches quotation_crud_handler pattern)
        # This ensures final_response_node can extract handler_result.get('output')
        return {
            "index": state.get("index", 0) + 1,
            "handler_result": response  # Raw agent response with 'output' key
        }

    except Exception as e:
        print(f"❌ ERROR in company_crud_handler_node: {str(e)}")
        import traceback
        traceback.print_exc()

        # Return error in handler_result format
        error_message = f"Error processing company request: {str(e)}"
        return {
            "index": state.get("index", 0) + 1,
            "handler_result": {
                "output": error_message,
                "intermediate_steps": []
            }
        }