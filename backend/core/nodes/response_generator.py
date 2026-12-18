from pydantic import BaseModel, Field
from ..state.agent_orchestrator_state import AgentOrchestratorState
from util_services.llm_wrapper import invoke_llm, workflow_model
from util_services.prompt_registry import get_prompt, fallback_message, trace
from util_services import progress
from util_services import language

class ResponseGeneratorOutput(BaseModel):
    final_message: str = Field(
        description="The conversational, empathetic, and professional message to show to the user."
    )

# Prompt text moved to backend/config/omni-staged.yaml -> prompts.core.response_generator

def _pluck_attached_document(agent_responses: dict | None):
    """Pull the first rendered document a worker flow returned, so it can ride
    the final response to the frontend chat (DocumentCard preview)."""
    for response in (agent_responses or {}).values():
        if isinstance(response, dict) and response.get("attached_document"):
            return response["attached_document"]
    return None


def _pluck_report(agent_responses: dict | None):
    """The report block (table / chart) a worker flow returned (report:query)."""
    for response in (agent_responses or {}).values():
        if isinstance(response, dict) and response.get("report"):
            return response["report"]
    return None


def _extract_pending_next_step(agent_responses: dict | None) -> dict | None:
    """Promote a worker flow's structured next-step offer to the orchestrator's
    pending_next_step, so a bare "yes" next turn resolves against it. Returns None
    when no worker offered a step — which clears any stale offer from last turn."""
    for response in (agent_responses or {}).values():
        step = response.get("next_step") if isinstance(response, dict) else None
        if step and step.get("reference"):
            return {
                "intent": "CALL_FINANCE_AGENT",
                "task": step["task"],
                "reference": step["reference"],
            }
    return None


def _prompt_safe_responses(agent_responses: dict | None) -> str:
    """Stringify worker responses for the LLM prompt, dropping the rendered
    document payload (whole JSX templates would bloat the prompt)."""
    if not agent_responses:
        return "None"
    sanitized = {
        agent: (
            {k: v for k, v in response.items() if k not in ("attached_document", "report")}
            if isinstance(response, dict) else response
        )
        for agent, response in agent_responses.items()
    }
    return str(sanitized)


def _fallback_reason(state: AgentOrchestratorState) -> str | None:
    """Why the fixed fallback reply applies this turn, or None."""
    intents = list(state.intents or [])
    if intents == ["UNCLEAR"]:
        return "router=UNCLEAR"
    # agent_responses_summary persists in the session checkpoint, so only trust
    # it when this turn actually routed to an agent.
    if not {"CALL_FINANCE_AGENT", "CALL_HR_AGENT"}.intersection(intents):
        return None
    for agent, resp in (state.agent_responses_summary or {}).items():
        if isinstance(resp, dict) and resp.get("status") == "unsupported":
            return f"{agent}: no workflow for {resp.get('unsupported_intents') or 'request'}"
    return None


def response_generator_node(state: AgentOrchestratorState):
    """
    Formats the final response in the user's preferred language.

    Contract:
    - Reads: user_input, intents, agent_responses_summary, routed_agents, no_subagent_needed, needs_clarification, clarification_questions
    - Writes: final_response (dict with status, messages, flag, attached_document)
    - Routes to: END (static edge)
    """
    try:
        print("[invoke][node][response_generator_node]")

        # Fixed fallback (omni-staged.yaml `fallback.message`) instead of an LLM
        # reply when the request is UNCLEAR or no finance workflow supports it.
        fallback_reason = _fallback_reason(state)
        if fallback_reason:
            trace("reply", source="fallback", reason=fallback_reason, intents=state.intents)
            return {
                "final_response": {
                    "status": "success",
                    "messages": fallback_message(language.reply_language(state.session_id, state.user_input)),
                    "flag": {
                        "routed_agents": state.routed_agents,
                        "no_subagent_needed": state.no_subagent_needed,
                    },
                    "attached_document": None,
                },
                "pending_next_step": None,
            }
        progress.step(state.session_id, "node:response_generator")

        # Report answers (report:query) quote numbers Python computed: re-phrasing them here
        # changed facts ("10 invoices" became "10 clients"), so they go out word for word.
        for resp in (state.agent_responses_summary or {}).values():
            if isinstance(resp, dict) and resp.get("verbatim") and resp.get("status") == "success" \
                    and isinstance(resp.get("result"), str) and resp["result"].strip():
                trace("reply", source="verbatim", intents=state.intents)
                return {
                    "final_response": {
                        "status": "success",
                        "messages": resp["result"],
                        "flag": {"routed_agents": state.routed_agents, "no_subagent_needed": state.no_subagent_needed},
                        "attached_document": _pluck_attached_document(state.agent_responses_summary),
                        "report": _pluck_report(state.agent_responses_summary),
                    },
                    "pending_next_step": None,
                }

        # Extract data from state to feed into the prompt
        agent_responses_str = _prompt_safe_responses(state.agent_responses_summary)
        missing_fields_str = ", ".join(state.missing_fields) if state.missing_fields else "None"
        intents_str = ", ".join(state.intents) if state.intents else "None"

        prompt = get_prompt("core.response_generator", 
            user_input=state.user_input,
            language_instruction=language.instruction(language.reply_language(state.session_id, state.user_input)),
            intents=intents_str,
            needs_clarification=state.needs_clarification,
            missing_fields=missing_fields_str,
            agent_responses=agent_responses_str
        )

        parsed_response = invoke_llm(prompt, ResponseGeneratorOutput, llm_model=workflow_model())
        trace("reply", source="llm", intents=state.intents,
              agents={k: (v.get("status") if isinstance(v, dict) else type(v).__name__)
                      for k, v in (state.agent_responses_summary or {}).items()},
              needs_clarification=state.needs_clarification)
        print(f"  [DEBUG] Generated Final Response: {parsed_response.final_message}")

        # Determine final status for the API contract
        status = "interrupt" if state.needs_clarification else "success"
        if "ERROR" in agent_responses_str:
            status = "error"

        return {
            "final_response": {
                "status": status,
                "messages": parsed_response.final_message,
                "flag": {
                    "routed_agents": state.routed_agents,
                    "no_subagent_needed": state.no_subagent_needed,
                },
                "attached_document": _pluck_attached_document(state.agent_responses_summary),
                "report": _pluck_report(state.agent_responses_summary),
            },
            # Always written so a consumed/absent offer can't linger across turns.
            "pending_next_step": _extract_pending_next_step(state.agent_responses_summary),
        }

    except Exception as e:
        print(f"[error][node][response_generator_node] {str(e)}")
        return {
            "final_response": {
                "status": "error",
                "messages": "I encountered an error trying to format my response. Please try again.",
                "flag": {
                    "routed_agents": state.routed_agents,
                    "no_subagent_needed": state.no_subagent_needed,
                },
            },
            "pending_next_step": None,
        }
