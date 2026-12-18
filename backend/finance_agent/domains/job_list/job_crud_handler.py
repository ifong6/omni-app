# app/finance_agent/handlers/job_crud_handler.py

from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.domains.job_list.job_crud_tools import job_crud_tools
from finance_agent.domains.job_list.job_query_tools import job_query_tools
from finance_agent.services.invoke_react_agent import invoke_react_agent
from util_services.prompt_registry import render_job_types_summary
import json
from util_services import progress, selection


def job_crud_handler_node(state: FinanceAgentState):
    progress.step(state.get("session_id"), "node:job_crud_handler")
    print("\n" + "=" * 100)
    print("[HANDLER_INVOKE][job_crud_handler_node]")
    print("=" * 100)

    user_input = state.get("user_input", "")
    index = state.get("index", 0)
    extracted_info = state.get("extracted_info") or {}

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
        # Compose: (1) registry rules → (2) user command → (3) memory context.
        # The registry summary is informational for the agent's planning trace;
        # actual rule application happens inside create_job_number_tool.

        # job:query is read-only: give it only the lookup tool (no numbering rules).
        job_intents = [i for i in (state.get("intents") or []) if i.startswith("job:")]
        query_only = bool(job_intents) and all(i == "job:query" for i in job_intents)
        tools = job_query_tools if query_only else job_crud_tools + job_query_tools

        # Job types + prefixes come from omni-staged.yaml -> job_types.
        registry_block = "" if query_only else render_job_types_summary()

        rich_input = user_input
        if extracted_info and isinstance(extracted_info, dict) and not query_only:
            context_str = json.dumps(extracted_info, ensure_ascii=False)
            rich_input = (
                f"{user_input}\n\n"
                f"[PRE-EXTRACTED CONTEXT FROM MEMORY]:\n"
                f"{context_str}\n"
                f"(Use the values above for Company Name and Job Title if missing from the sentence below)"
            )
            if extracted_info.get("company_name") and extracted_info.get("job_items"):
                # Already extracted from the user's words — re-extracting can drop or
                # alter them (e.g. "幫 明星系公司" as the client, 外墙检测 -> 外牆檢測).
                rich_input += (
                    "\nIMPORTANT: company_name and job_items above are final. Use them EXACTLY, "
                    "character for character, as client and job_title (never convert between "
                    "Simplified and Traditional Chinese). Do NOT call extract_job_info_list_tool."
                )

        if registry_block:
            # Today's date lets the agent turn "12月20日交" / "due next Friday" into a due_date.
            from datetime import date as _date
            registry_block += f"\nToday is {_date.today().isoformat()} (for due_date, YYYY-MM-DD)."
            rich_input = f"{registry_block}\n\n{rich_input}"

        print(f"[HANDLER] Passing RICH input to React agent:\n{rich_input}")

        # Pass the RICH input to the agent
        response = invoke_react_agent(tools=tools, user_input=rich_input, session_id=state.get("session_id"))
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
        output = response.get("output")
        listed = _listed_jobs(response.get("intermediate_steps") or [])
        if listed is not None:
            # Remember the numbered list so the user can pick "1", "1,3" or "all"
            # after tapping an action chip (an empty list gets "New job" instead).
            selection.save_listed(state.get("session_id"), "job:query", listed)
        if listed:
            # Give the reply the same numbering.
            numbered = "\n".join(
                f"{i}. {j.get('job_no')} 「{j.get('title')}」 — {j.get('client') or 'N/A'} — {j.get('status')}"
                for i, j in enumerate(listed, 1)
            )
            output = f"{output}\n\nNumbered job list (keep these numbers):\n{numbered}"
        elif listed is not None:
            # Empty result: the reply gets a "New job" chip (omni-staged.yaml empty_actions).
            output = (f"{output}\n\nNo jobs matched. In one short sentence, offer to "
                      "create a new job with the New job button.")
        handler_result = {
            "input": response.get("input"),
            "output": output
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

def _listed_jobs(intermediate_steps) -> list[dict] | None:
    """Jobs from the last list_jobs_tool result in this run, in tool order.
    None when the tool didn't run (nothing was listed)."""
    for action, observation in reversed(intermediate_steps):
        if getattr(action, "tool", "") != "list_jobs_tool":
            continue
        try:
            data = json.loads(observation) if isinstance(observation, str) else observation
            return list((data or {}).get("jobs") or [])
        except (ValueError, TypeError):
            return None
    return None
