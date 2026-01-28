from ..config.MainFlowState import MainFlowState
from ..prompts.aggregation_prompt_template import AGGREGATION_PROMPT_TEMPLATE, AggregationOutput
# TODO: implement invoke_openai_llm in utils or create llm module
# from app.llm.invoke_openai_llm import invoke_openai_llm
from ..utils.response_normalizer import normalize_response
from ..utils.agent_response import ResponseStatus


def aggregation_agent_node(state: MainFlowState):
    print("[MAIN FLOW_INVOKE][aggregation_agent_node]")
    agent_responses = state.agent_responses_summary or {}

    print(f"  [DEBUG] agent_responses_summary: {agent_responses}")

    if not agent_responses:
        print("  [DEBUG] No agent responses to aggregate!")
        return {"final_response": {"status": "empty", "messages": "No responses to aggregate."}}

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
        return {"final_response": {"status": overall, "messages": msg}}

    # Multiple agents: use LLM to synthesize
    formatted = [f"**{n.agent_name}**:\n{n.message}" for n in normalized]
    prompt = AGGREGATION_PROMPT_TEMPLATE.format(responses="\n\n".join(formatted))
    out = invoke_openai_llm(prompt, AggregationOutput)

    msg = out.get("synthesized_message") if isinstance(out, dict) else getattr(out, "synthesized_message", "")
    if not msg:
        msg = str(out)

    return {"final_response": {"status": overall, "messages": msg}}
