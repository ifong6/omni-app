import threading

from ..state.agent_orchestrator_state import AgentOrchestratorState
from concurrent.futures import ThreadPoolExecutor, as_completed
from util_services import timing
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

# ---------------------------------------------------------------------------
# Paused workers. On resume LangGraph re-runs this whole node; without this the
# worker flow would be started from scratch again (intent analysis, extraction,
# the clarifier…) only to be thrown away at interrupt(). Remembering which
# worker paused (and its question) lets the re-run jump straight to the resume.
# In memory on purpose: after a restart the node simply takes the old path.
# ---------------------------------------------------------------------------
_paused_lock = threading.Lock()
_PAUSED: dict = {}   # session_id -> (agent_type, first interrupt value)
# Results of follow-up rounds already answered in this pause sequence. A worker
# can ask several questions in a row; each is its own interrupt() in this node,
# and on every resume LangGraph replays the earlier interrupt() calls, so the
# earlier answers must not be sent to the worker again.
_ROUNDS: dict = {}   # session_id -> [result of round 0, round 1, …]


def _remember_paused(session_id: str, agent_type: str, value) -> None:
    with _paused_lock:
        _PAUSED[session_id] = (agent_type, value)
        _ROUNDS[session_id] = []


def _paused_for(session_id: str):
    with _paused_lock:
        return _PAUSED.get(session_id)


def forget_paused(session_id: str) -> None:
    """Called when a new message starts a fresh flow (main_server) or a resume finished."""
    with _paused_lock:
        _PAUSED.pop(session_id, None)
        _ROUNDS.pop(session_id, None)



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

        # Resuming a paused worker: skip re-running it, go straight to interrupt().
        paused = _paused_for(state.session_id)
        if paused and len(agents) == 1 and paused[0] == agents[0]:
            agent_type, value = paused
            print(f"  [DEBUG] Resuming paused {agent_type} directly (no re-run)")
            response = process_interrupt_and_resume(state, agent_type, value)
            forget_paused(state.session_id)
            return {
                "agent_responses_summary": {agent_type: response},
                "routed_agents": agents,
                "no_subagent_needed": False,
            }

        agent_payloads = []
        for agent_type in agents:
            payload = {
                "user_input": state.user_input,
                "agent_type": agent_type,
                "session_id": state.session_id,
                "active_context": state.active_context,
            }
            agent_payloads.append((agent_type, payload))

        agent_responses = {}

        with ThreadPoolExecutor() as executor:
            future_to_agent = {
                executor.submit(timing.carry(call_worker_agent), payload): agent_type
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
                        _remember_paused(state.session_id, agent_type, response.get("result", {}))
                        response = process_interrupt_and_resume(state, agent_type, response.get("result", {}))
                        forget_paused(state.session_id)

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
                    _remember_paused(state.session_id, agent_type, val)
                    agent_responses[agent_type] = process_interrupt_and_resume(state, agent_type, val)
                    forget_paused(state.session_id)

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
    """Pause the orchestrator on the worker's question and resume the worker
    with the user's answer — repeatedly, while the worker keeps asking.

    Round N is the N-th interrupt() in this node. When LangGraph re-runs the
    node on a later resume, rounds already answered return their stored result
    instead of resuming the worker a second time.
    """
    session_id = state.session_id
    value = raw_interrupt_value
    round_no = 0
    while True:
        interrupt_value = value.copy() if isinstance(value, dict) else {"messages": value}
        # INJECT FLAGS for Frontend
        interrupt_value["interrupted_agent"] = agent_type
        interrupt_value["session_id"] = session_id
        interrupt_value["needsHumanFeedback"] = True

        # --- PAUSE EXECUTION HERE (raises GraphInterrupt until answered) ---
        user_feedback = interrupt(interrupt_value)

        with _paused_lock:
            done = _ROUNDS.setdefault(session_id, [])
            replayed = done[round_no] if round_no < len(done) else None
        if replayed is not None:
            result = replayed
        else:
            print(f"  [DEBUG] 🔄 RESUMED {agent_type} (round {round_no + 1}) with feedback: {user_feedback}")
            result = handle_inline_resume(state, agent_type, user_feedback)
            with _paused_lock:
                _ROUNDS.setdefault(session_id, []).append(result)

        # The worker asked another question: pause again on it.
        if isinstance(result, dict) and result.get("status") == "interrupt":
            value = result.get("result") or {}
            round_no += 1
            continue
        return result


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
