from ..state.agent_orchestrator_state import AgentOrchestratorState
from ..prompts.aggregation_prompt_template import AGGREGATION_PROMPT_TEMPLATE, AggregationOutput
from util_services.llm_wrapper import invoke_llm, workflow_model
from ..services.response_normalizer import normalize_response
from ..services.agent_response import ResponseStatus


def aggregation_agent_node(state: AgentOrchestratorState):
    """
    Aggregates and normalizes responses from multiple worker agents.

    Contract:
    - Reads: agent_responses_summary, user_input
    - Writes: final_response (normalized aggregated response)
    - Routes to: END (if used as terminal node)
    """
    try:
        print("[invoke][node][aggregation_agent_node]")
        agent_responses = state.agent_responses_summary or {}

        print(f"  [DEBUG] agent_responses_summary: {agent_responses}")

        if not agent_responses:
            print("  [DEBUG] No agent responses to aggregate!")
            return {
                "final_response": {
                    "status": "empty",
                    "messages": "No responses to aggregate.",
                    "flag": {
                        "routed_agents": state.routed_agents,
                        "no_subagent_needed": state.no_subagent_needed,
                    },
                }
            }

        # Normalize all responses
        normalized = []
        for agent_name, resp in agent_responses.items():
            n = normalize_response(agent_name, resp)
            normalized.append(n)

        # Determine overall status
        statuses = [n.status for n in normalized]
        if any(s == ResponseStatus.ERROR for s in statuses):
            overall = "error"
        elif any(s == ResponseStatus.SUCCESS for s in statuses):
            overall = "success"
        elif any(s == ResponseStatus.PARTIAL for s in statuses):
            overall = "partial"
        else:
            overall = "empty"

        # Single agent: pass through directly (no LLM needed)
        if len(normalized) == 1:
            msg = normalized[0].message
            print(f"  [DEBUG] Single agent response, passing through: {msg[:100]}...")
            return {
                "final_response": {
                    "status": overall,
                    "messages": msg,
                    "flag": {
                        "routed_agents": state.routed_agents,
                        "no_subagent_needed": state.no_subagent_needed,
                    },
                }
            }

        # Multiple agents: use LLM to synthesize
        formatted = [f"**{n.agent_name}**:\n{n.message}" for n in normalized]
        prompt = AGGREGATION_PROMPT_TEMPLATE.format(responses="\n\n".join(formatted))
        out = invoke_llm(prompt, AggregationOutput, llm_model=workflow_model())

        msg = out.get("synthesized_message") if isinstance(out, dict) else getattr(out, "synthesized_message", "")
        if not msg:
            msg = str(out)

        return {
            "final_response": {
                "status": overall,
                "messages": msg,
                "flag": {
                    "routed_agents": state.routed_agents,
                    "no_subagent_needed": state.no_subagent_needed,
                },
            }
        }
    except Exception as e:
        print(f"[error][node][aggregation_agent_node] {str(e)}")
        return {
            "final_response": {
                "status": "error",
                "messages": f"Aggregation failed: {str(e)}",
                "flag": {
                    "routed_agents": state.routed_agents,
                    "no_subagent_needed": state.no_subagent_needed,
                },
            }
        }
