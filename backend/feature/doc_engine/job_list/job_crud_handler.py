# app/finance_agent/handlers/job_crud_handler.py

from app.finance_agent.agent_config.FinanceAgentState import FinanceAgentState
from app.finance_agent.job_list.job_crud_tools import job_crud_tools
from app.finance_agent.utils.invoke_react_agent import invoke_react_agent
import json


def job_crud_handler_node(state: FinanceAgentState):
    print("\n" + "=" * 100)
    print("[HANDLER_INVOKE][job_crud_handler_node]")
    print("=" * 100)

    # ----- FIXED: Direct attribute access (FinanceAgentState is Pydantic, not dict) -----
    # FinanceAgentState is a Pydantic BaseModel, so we use dot notation
    user_input = state.user_input
    index = state.index
    extracted_info = state.extracted_info or {}
    # ----- END FIXED -----

    print(f"[HANDLER] User input: {user_input}")
    print(f"[HANDLER] Extracted Context: {extracted_info}")
    print("=" * 100)

    # ----- Type safety check for user_input -----
    if not user_input:
        return {
            "index": index + 1,
            "handler_result": {"status": "error", "message": "user_input is required"}
        }

    response = None  # Initialize for error handling

    try:
        # ----- UPDATED: Context Injection Logic -----
        # We combine the user's latest command with the memory we collected earlier

        rich_input = user_input
        if extracted_info and isinstance(extracted_info, dict):
            # Format the dictionary into a readable string for the LLM
            context_str = json.dumps(extracted_info, ensure_ascii=False)
            rich_input = (
                f"{user_input}\n\n"
                f"[PRE-EXTRACTED CONTEXT FROM MEMORY]:\n"
                f"{context_str}\n"
                f"(Use the values above for Company Name and Job Title if missing from the sentence below)"
            )

        print(f"[HANDLER] Passing RICH input to React agent:\n{rich_input}")

        # Pass the RICH input to the agent
        response = invoke_react_agent(tools=job_crud_tools, user_input=rich_input)
        # ----- END UPDATED -----

        print("\n" + "=" * 100)
        print("[HANDLER] REACT AGENT RESPONSE:")
        print("=" * 100)
        print(f"Response type: {type(response)}")

        if isinstance(response, dict):
            print(f"Response keys: {list(response.keys())}")

            output = response.get('output', 'NOT FOUND')
            print(f"\n[FINAL OUTPUT]: {output}")

            # Print intermediate steps to see what tools were called
            intermediate_steps = response.get('intermediate_steps', [])
            print(f"\n[TOOL EXECUTION TRACE]")
            print(f"Total steps executed: {len(intermediate_steps)}")

            if not intermediate_steps:
                print("⚠️  WARNING: No tools were executed by React agent!")

            for idx, (action, observation) in enumerate(intermediate_steps, 1):
                print(f"\n{'=' * 80}")
                print(f"Step {idx}:")
                print(f"  Tool: {action.tool}")
                print(f"  Input Type: {type(action.tool_input)}")
                print(f"  Input: {action.tool_input}")

                # Print full output (no truncation for JSON responses)
                obs_str = str(observation)
                print(f"  Output: {obs_str}")

                # Check for errors in observation
                if "error" in obs_str.lower() or "failed" in obs_str.lower():
                    print(f"  ⚠️  ERROR DETECTED IN OBSERVATION!")

            print("=" * 80)

            # Check if job was actually created by looking for success indicators
            success_indicators = ["successfully created", "job no", "jcp-", "jicp-", "updated"]
            has_success = any(indicator in output.lower() for indicator in success_indicators)

            if not has_success:
                print(f"\n⚠️  WARNING: Job creation may have failed - no success indicators found in output")
                print(f"Output: {output}")
        else:
            print(f"⚠️  Unexpected response type: {response}")

    except Exception as e:
        print("\n" + "=" * 100)
        print(f"❌ ERROR in job_crud_handler_node: {str(e)}")
        print("=" * 100)
        import traceback
        traceback.print_exc()
        print("=" * 100)

    print(f"\n[HANDLER] Incrementing index from {index} to {index + 1}")
    print("=" * 100 + "\n")

    # Return only serializable parts (exclude intermediate_steps with AgentAction objects)
    if response and isinstance(response, dict):
        handler_result = {
            "input": response.get("input"),
            "output": response.get("output")
        }
    else:
        handler_result = {
            "input": user_input,
            "output": "Handler failed to process request."
        }

    return {
        "index": index + 1,
        "handler_result": handler_result
    }