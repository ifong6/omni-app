from app.finance_agent.state.FinanceAgentState import FinanceAgentState
from app.finance_agent.domains.company.company_crud_tools import company_crud_tools
from app.finance_agent.services.invoke_react_agent import invoke_react_agent

def company_crud_handler_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][company_crud_handler_node]")

    try:
        response = invoke_react_agent(tools=company_crud_tools, user_input=state.get("user_input", ""))
        print("response: ", response)

        # Append result to handler_results list
        current_results = state.get("handler_results") or []

        # Extract output and ensure it's a string (not AIMessage or other object)
        if isinstance(response, dict):
            output = response.get("output", str(response))
        else:
            output = str(response)

        # If output has a 'content' attribute (like AIMessage), extract it
        if hasattr(output, 'content'):
            output = output.content

        # Final safety: ensure it's a string
        output = str(output)

        current_results.append({
            "handler": "company_crud_handler",
            "result": output
        })

        return {
            "validation_passed": True,
            "index": state.get("index", 0) + 1,
            "handler_results": current_results
        }

    except Exception as e:
        print(f"❌ ERROR in company_crud_handler_node: {str(e)}")
        import traceback
        traceback.print_exc()

        # Set error response to return to user
        error_message = f"Error processing company request: {str(e)}"
        return {
            "validation_passed": False,
            "final_response": error_message,
            "index": state.get("index", 0) + 1
        }