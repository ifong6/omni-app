from ..state.agent_orchestrator_state import AgentOrchestratorState
from concurrent.futures import ThreadPoolExecutor, as_completed
# TODO: implement RequestBody in utils.Request or create separate module
# from app.utils.Request import RequestBody
from ..api_contract.request_models import HumanFeedbackRequest

# 1. NATIVE LANGGRAPH TOOLS
from langgraph.types import interrupt
from langgraph.errors import GraphInterrupt

# 2. YOUR CUSTOM EXCEPTION
from ..utils.exceptions import InterruptException

# Worker flows — populated as agents are implemented
from finance_agent.graph.finance_agent_flow import finance_agent_flow, resume_agent

WORKER_FLOWS: dict = {
    "finance_agent": finance_agent_flow,
}
WORKER_RESUME_FLOWS: dict = {
    "finance_agent": resume_agent,
}



def orchestrator_agent_node(state: AgentOrchestratorState):
    """
    Delegates work to registered worker flows and aggregates results.

    Contract:
    - Reads: identified_agents, user_input, session_id
    - Writes: agent_responses_summary, routed_agents, no_subagent_needed, active_agent, interrupted_agent, human_feedback
    - Routes to: validator (static edge)
    - Special: Can interrupt() for human feedback
    """
    try:
        print("[invoke][node][orchestrator_agent_node]")
        agents = getattr(state, "identified_agents", []) or []
        if not agents:
            return {
                "agent_responses_summary": {},
                "routed_agents": [],
                "no_subagent_needed": True,
            }

        print(f"  [DEBUG] Found {agents} to delegate to")

        agent_payloads = []
        for agent_type in agents:
            payload = {
                "user_input": state.user_input,
                "agent_type": agent_type,
                "session_id": state.session_id
            }
            agent_payloads.append((agent_type, payload))

        agent_responses = {}

        with ThreadPoolExecutor() as executor:
            future_to_agent = {
                executor.submit(call_worker_agent, payload): agent_type
                for agent_type, payload in agent_payloads
            }

            for future in as_completed(future_to_agent):
                agent_type = future_to_agent[future]

                try:
                    # 1. Get result from Worker Thread
                    # If worker raises InterruptException, it happens here.
                    response = future.result(timeout=60000)

                    # SCENARIO A: Worker returned a Dict (Manual return)
                    if isinstance(response, dict) and response.get("status") == "interrupt":
                        print(f"  [DEBUG] Dictionary Interrupt detected from {agent_type}")
                        response = process_interrupt_and_resume(state, agent_type, response.get("result", {}))

                    agent_responses[agent_type] = response
                    print(f"  [DEBUG] Successfully processed response from {agent_type}")

                # ---------------------------------------------------------
                # SCENARIO B: Worker raised Custom InterruptException
                # ---------------------------------------------------------
                except InterruptException as e:
                    print(f"  [DEBUG] Custom InterruptException caught from {agent_type}")
                    # Extract value
                    val = getattr(e, "value", str(e))
                    # Trigger Agent Orchestrator Interrupt
                    agent_responses[agent_type] = process_interrupt_and_resume(state, agent_type, val)

                # ---------------------------------------------------------
                # SCENARIO C: Native GraphInterrupt
                # ---------------------------------------------------------
                except GraphInterrupt as e:
                    # If process_interrupt_and_resume() called interrupt(), it raises this exception.
                    # We must re-raise it so LangGraph Agent Orchestrator knows to stop.
                    print("  [DEBUG] Bubbling up Native GraphInterrupt from Orchestrator")
                    raise e

                # ---------------------------------------------------------
                # Generic Error Handling
                # ---------------------------------------------------------
                except Exception as e:
                    # Safety check: Is this actually a GraphInterrupt disguised?
                    if type(e).__name__ == "GraphInterrupt":
                        print("  [DEBUG] Bubbling up Native GraphInterrupt (via generic catch)")
                        raise e

                    # Handle actual errors
                    print(f"  [DEBUG] Generic Exception: {e}")
                    agent_responses[agent_type] = {
                        "status": "error", "message": f"Worker failed: {str(e)}"
                    }

        print("  [DEBUG] All parallel agent calls completed")

        # Pass full responses (preserve status for aggregation)
        return {
            "agent_responses_summary": agent_responses,
            "routed_agents": agents,
            "no_subagent_needed": False,
        }
    except GraphInterrupt:
        raise
    except Exception as e:
        print(f"[error][node][orchestrator_agent_node] {str(e)}")
        return {
            "agent_responses_summary": {},
            "routed_agents": [],
            "no_subagent_needed": True,
        }


def process_interrupt_and_resume(state, agent_type, raw_interrupt_value):
    """
    1. Prepares payload.
    2. Calls interrupt() -> RAISES GraphInterrupt.
    3. Resumes on callback.
    """
    interrupt_value = {}
    if isinstance(raw_interrupt_value, dict):
        interrupt_value = raw_interrupt_value.copy()
    else:
        interrupt_value = {"messages": raw_interrupt_value}

    # INJECT FLAGS for Frontend
    interrupt_value["interrupted_agent"] = agent_type
    interrupt_value["session_id"] = state.session_id
    interrupt_value["needsHumanFeedback"] = True

    # --- PAUSE EXECUTION HERE ---
    # This raises GraphInterrupt.
    # The 'except GraphInterrupt' block in orchestrator_agent_node receives this.
    # It must RE-RAISE it.
    user_feedback = interrupt(interrupt_value)

    print(f"  [DEBUG] 🔄 RESUMED {agent_type} with feedback: {user_feedback}")
    return handle_inline_resume(state, agent_type, user_feedback)


def handle_inline_resume(state: AgentOrchestratorState, agent_type: str, feedback_text: str) -> dict:
    resume_fn = WORKER_RESUME_FLOWS.get(agent_type)
    if not resume_fn: return {"status": "error", "message": f"No resume function for {agent_type}"}
    try:
        result = resume_fn(HumanFeedbackRequest(session_id=state.session_id, message=feedback_text))
        # ----- NEW CODE: Type Safety - Ensure return is always dict -----
        if result is None:
            return {
                "status": "error",
                "message": f"Resume returned None for {agent_type}"
            }

        if not isinstance(result, dict):
            return {
                "status": "success",
                "result": result
            }
        # ----- END NEW CODE -----
        return result

    except Exception as e:
        if type(e).__name__ in ["GraphInterrupt", "InterruptException"]: raise e
        return {
            "status": "error", "message": f"Resume failed: {str(e)}"
        }


def call_worker_agent(payload: dict) -> dict:
    agent_type = payload.get("agent_type")
    # ----- NEW CODE: Type Safety - Ensure agent_type is a string -----
    if not agent_type or not isinstance(agent_type, str):
        return {
            "status": "error",
            "message": "Invalid or missing agent_type in payload"
        }
    # ----- END NEW CODE -----
    flow_fn = WORKER_FLOWS.get(agent_type)

    if not flow_fn: return {
        "status": "error",
        "message": f"No flow found for {agent_type}"
    }

    try:
        return flow_fn(payload)

    except Exception as e:
        # If the worker raises InterruptException, let it bubble to ThreadPool
        if type(e).__name__ in ["GraphInterrupt", "InterruptException"]: raise
        raise e
