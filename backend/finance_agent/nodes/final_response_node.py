import json
from finance_agent.state.FinanceAgentState import FinanceAgentState

def final_response_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][final_response_node]")

    try:
        # Use dict-style access for TypedDict
        handler_result = state.get("handler_result")

        # Debug logging
        print(f"[DEBUG] handler_result type: {type(handler_result)}")
        if isinstance(handler_result, dict):
            print(f"[DEBUG] handler_result keys: {list(handler_result.keys())}")
            print(f"[DEBUG] handler_result['output']: {handler_result.get('output', 'NOT FOUND')}")

        # Validate handler_result exists
        if not handler_result:
            return {
                "finance_flow_output": "The task was processed, but no response was generated. Please try again."
            }

        # Validate handler_result is a dict with output key
        if not isinstance(handler_result, dict):
            return {
                "finance_flow_output": "The task was processed, but the response format was unexpected. Please try again."
            }

        # Extract and validate output
        output = handler_result.get('output')

        if output is None:
            return {
                "finance_flow_output": "The task was processed, but no output was returned. Please try again or contact support."
            }

        print(f"[DEBUG] Extracted output: {output}")

        # Build structured response
        response = {
            "message": str(output),
            "data": state.get("extracted_info") or {},
        }

        # Include filled template if available
        filled_template = state.get("filled_template")
        if filled_template:
            print(f"[DEBUG] Including filled template: {filled_template.get('template_name')}")
            response["template"] = filled_template

        return {
            "finance_flow_output": json.dumps(response, ensure_ascii=False)
        }

    except Exception as e:
        print(f"❌ ERROR in final_response_node: {str(e)}")
        return {
            "finance_flow_output": f"An error occurred while processing: {str(e)}"
        }
