from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.prompts.intent_analyzer_prompt_template import FinanceIntentOutput
from util_services.prompt_registry import get_prompt, render_workflow_intents, workflow_ids, trace
from util_services import progress
from util_services.llm_wrapper import invoke_llm, workflow_model

_MIN_SHORT = 2   # a short form must keep at least the first 2 characters of the stored name (嘉信 -> 嘉信工程測試有限公司)


def _squash(text) -> str:
    return "".join(str(text or "").split()).lower()


def _client_name(job) -> str:
    c = job.get("client")
    return (c.get("name") if isinstance(c, dict) else c) or ""


def _known_parties(message: str) -> str:
    """Record lookup, not meaning: which companies ALREADY IN THE RECORDS the message names (full name or the
    start of it), and whether each one has billed the firm (vendor) or been billed by it (client). The LLM
    still decides the intent from this fact plus the wording."""
    try:
        from storage.tinydb_job_store import job_db
        from storage.tinydb_payable_store import payable_db

        roles = {}
        for r in payable_db.bills() + payable_db.payments():
            if (r.get("vendor_name") or "").strip():
                roles.setdefault(r["vendor_name"].strip(), set()).add("VENDOR — bills us, we pay it")
        for j in job_db.list_all():
            if _client_name(j).strip():
                roles.setdefault(_client_name(j).strip(), set()).add("CLIENT — we bill it, it pays us")

        text = _squash(message)
        found = []
        for name, role in roles.items():
            n = _squash(name)
            k = next((k for k in range(len(n), _MIN_SHORT - 1, -1) if n[:k] in text), 0)
            if k:
                found.append((k, name, role))
        if not found:
            return "(no company from the records is named)"
        found.sort(key=lambda f: (not any(r.startswith("VENDOR") for r in f[2]), -f[0]))   # vendors first
        return "\n".join(f"- {name}: {' and '.join(sorted(role))}" for _, name, role in found[:5])
    except Exception:
        return "(not available)"


def _split_supported(intents: list[str] | None, session_id: str | None = None) -> tuple[list[str], list[str]]:
    """Keep only intents that have a workflow in omni-staged.yaml (and register
    them for live progress labels)."""
    allowed = set(workflow_ids())
    intents = intents or []
    supported = [i for i in intents if i in allowed]
    progress.set_workflows(session_id, supported)
    if supported:
        progress.step(session_id, "finance.intent")
    return supported, [i for i in intents if i not in allowed]


def intent_analyzer_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][intent_analyzer_node]")

    # Use dict-style access for TypedDict
    intents = state.get("intents")
    user_input = state.get("user_input", "")
    messages = state.get("messages", [])

    # If intents pre-set (e.g. from direct API call), skip LLM classification
    if intents:
        new_messages = [{"type": "human", "content": user_input}]
        supported, unsupported = _split_supported(intents, state.get("session_id"))
        trace("finance.intent", source="preset", asked=intents, supported=supported,
              unsupported=unsupported, next="fallback" if not supported else "workflow")
        return {
            "intents": supported,
            "unsupported_intents": unsupported,
            "messages": new_messages,
            "human_clarification_flag": False,
        }

    # Append the current user input to messages for this turn
    new_messages = [{"type": "human", "content": user_input}]

    # Shared conversation window (same memory as the orchestrator), loaded by
    # finance_agent_flow. Falls back to this graph's own messages if absent.
    shared_history = state.get("conversation_history")
    if shared_history:
        conversation_history = "Conversation History:\n" + shared_history
    elif messages and len(messages) > 0:
        formatted_messages = []
        for msg in messages:
            # Handle both dict and Message object formats
            if isinstance(msg, dict):
                role = "Human" if msg.get('type') == 'human' else "AI"
                content = msg.get('content', '')
            else:
                # Message object (AIMessage, HumanMessage, etc.)
                role = "Human" if msg.type == 'human' else "AI"
                content = msg.content
            formatted_messages.append(f"{role}: {content}")
        conversation_history = "Conversation History:\n" + "\n".join(formatted_messages)
    else:
        conversation_history = "Conversation History:\n(No previous messages)"

    system_prompt = get_prompt(
        "finance.intent_analyzer",
        user_input=user_input,
        conversation_history=conversation_history,
        workflow_intents=render_workflow_intents("    "),
        known_parties=_known_parties(user_input),
    )
    parsed_response = invoke_llm(system_prompt, FinanceIntentOutput, llm_model=workflow_model())

    try:
        # parsed_response is a Pydantic object from invoke_llm
        print(f"[DEBUG] parsed_response type: {type(parsed_response)}")
        print(f"[DEBUG] parsed_response: {parsed_response}")

        intents = parsed_response.intents
        llm_result_msg = parsed_response.messages[-1] if parsed_response.messages else "Intent analysis completed"
        human_clarification_flag = parsed_response.human_clarification_flag

        print(f"[DEBUG] Extracted intents: {intents}")
        supported, unsupported = _split_supported(intents, state.get("session_id"))
        trace("finance.intent", asked=intents, supported=supported, unsupported=unsupported,
              next="fallback" if not supported else "workflow")

        # Append AI response to messages
        new_messages.append({"type": "ai", "content": llm_result_msg})

        return {
            "intents": supported,
            "unsupported_intents": unsupported,
            "messages": new_messages,
            "human_clarification_flag": human_clarification_flag
        }

    except Exception as e:
        print(f"[HANDLER_ERROR][finance_intent_analyzer_node]: {str(e)}")
        return {
            "intents": [],
            "messages": [{"type": "ai", "content": f"Error: {str(e)}"}],
            "human_clarification_flag": False
        }

