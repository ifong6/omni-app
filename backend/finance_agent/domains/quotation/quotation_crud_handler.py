from app.finance_agent.state.FinanceAgentState import FinanceAgentState
from app.finance_agent.domains.quotation.quotation_crud_tools import quotation_crud_tools
from app.finance_agent.services.invoke_react_agent import invoke_react_agent
from app.finance_agent.domains.quotation.utils.format_quotation_response import (
    format_quotation_response,
    print_quotation_request
)

def quotation_crud_handler_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][quotation_crud_handler_node]")

    # Print request for logging/debugging (server-side only)
    print_quotation_request(state.get("user_input", ""))

    # Execute the agent (job_no should already exist before quotation creation)
    response = invoke_react_agent(
        tools=quotation_crud_tools,
        user_input=state.get("user_input", "")
    )

    # Format response and print for logging/debugging (server-side only)
    # This prints detailed logs but returns clean data
    formatted_response = format_quotation_response(response)

    # Return clean data structure for frontend (no print output)
    return {
        "index": state.get("index", 0) + 1,
        "quotation_response": formatted_response  # Clean JSON data for frontend
    }


    
