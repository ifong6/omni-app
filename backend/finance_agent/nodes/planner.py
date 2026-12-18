from finance_agent.state.FinanceAgentState import FinanceAgentState
from util_services.llm_wrapper import invoke_llm, workflow_model
from finance_agent.prompts.planning_prompt_template import PlannerOutput
from util_services.prompt_registry import get_prompt

_DOMAIN_ORDER = ["job", "quotation", "invoice", "receipt", "payable", "report"]
_HANDLER_BY_DOMAIN = {d: f"{d}_crud_handler" for d in _DOMAIN_ORDER}
_HANDLER_BY_DOMAIN["report"] = "report_handler"   # read-only reports (report:query)
_HANDLER_BY_DOMAIN["payable"] = "payable_handler"  # vendor bills / payments (payable:record)


def planner_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][planner_node]")
    print(f"  [DEBUG] Current intents: {state.get('intents')}")
    print(f"  [DEBUG] Current index: {state.get('index')}")

    # Deterministic: "<domain>:<action>" intents map 1:1 to a handler, run in
    # pipeline order (a job before its quotation, before its invoice, …).
    # The LLM is only asked for a domain that isn't listed here.
    intents = state.get("intents") or []
    domains = [str(i).split(":", 1)[0] for i in intents]
    if domains and all(d in _HANDLER_BY_DOMAIN for d in domains):
        next_handlers = [_HANDLER_BY_DOMAIN[d] for d in sorted(set(domains), key=_DOMAIN_ORDER.index)]
    else:
        system_prompt = get_prompt("finance.planner", intents=intents)
        next_handlers = invoke_llm(system_prompt, PlannerOutput, llm_model=workflow_model()).next_handlers

    print(f"  [DEBUG] Planner returned next_handlers: {next_handlers}")

    return {
        "next_handlers": next_handlers,
        # A new plan defines a new handler queue — reset the cursor. Without
        # this, the index checkpointed from a previous run on the same
        # thread_id makes route_to_next_handler skip the handlers entirely.
        "index": 0,
    }