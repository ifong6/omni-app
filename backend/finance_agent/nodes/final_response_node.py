from finance_agent.nodes.follow_up import compose_followup, derive_next_step
from finance_agent.state.FinanceAgentState import FinanceAgentState
from util_services.prompt_registry import fallback_message
from util_services import language

def final_response_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][final_response_node]")

    try:
        # Use dict-style access for TypedDict
        handler_result = state.get("handler_result")

        # Nothing in the request matched a workflow in omni-staged.yaml.
        if not state.get("intents"):
            return {"finance_flow_output": fallback_message(
                language.reply_language(state.get("session_id"), state.get("user_input")))}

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

        base = str(output)
        tail = compose_followup(state.get("intents"), base)
        message = f"{base}\n\n{tail}" if tail else base

        result = {"finance_flow_output": message}

        # Persist the structured offer only when it carries a usable reference —
        # a "yes" next turn is worthless without the job/quotation number.
        next_step = derive_next_step(state.get("intents"), base)
        if next_step and next_step.get("reference"):
            result["pending_next_step"] = next_step

        return result

    except Exception as e:
        print(f"❌ ERROR in final_response_node: {str(e)}")
        return {
            "finance_flow_output": f"An error occurred while processing: {str(e)}"
        }
