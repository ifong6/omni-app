import json

from langchain_core.messages import AIMessage, HumanMessage

from finance_agent.state.FinanceAgentState import FinanceAgentState
from util_services.prompt_registry import field_label, missing_details_text
from finance_agent.prompts.clarifier_prompt_template import ClarificationMessage
from util_services.prompt_registry import get_prompt
from util_services.llm_wrapper import invoke_llm, workflow_model
from langgraph.types import interrupt
from util_services import progress
from util_services import language

# On resume, LangGraph re-executes the whole node, which would re-run the LLM
# composition. Memoize by inputs so the resume pass reuses the same question.
_COMPOSE_CACHE: dict = {}
_COMPOSE_CACHE_MAX = 16
# The question actually shown, per session. The reply language follows the
# user's latest message, so on resume (a new message) the compose cache above
# misses; reusing the asked question avoids a second, discarded LLM call.
_ASKED: dict = {}   # session_id -> ((missing fields, user_input), question)

def clarifier_node(state: FinanceAgentState):
    progress.step(state.get("session_id"), "node:clarifier")
    print("[FINANCE FLOW_INVOKE][clarifier_node]")

    # A node upstream (e.g. invoice scope confirmation) may supply the exact
    # question; use it verbatim instead of composing from missing fields.
    session_id = state.get("session_id")
    asked_key = (tuple(state.get("missing_fields") or []), state.get("user_input"))
    override = state.get("clarification_override")
    asked = _ASKED.get(session_id)
    if override:
        question = override
    elif asked and asked[0] == asked_key:
        question = asked[1]   # resume pass: same question the user already saw
    else:
        question = build_clarification_message(
            missing_fields=state.get("missing_fields") or [],
            already_provided=state.get("extracted_info"),
            user_input=state.get("user_input"),
            optional_fields=state.get("optional_missing_fields") or [],
            reply_language=language.reply_language(state.get("session_id"), state.get("user_input")),
        )

    print(f"  [DEBUG] Clarification question: {question}")
    _ASKED[session_id] = (asked_key, question)

    # Interrupt and wait for user response
    feedback = interrupt({
        "messages": question
    })

    _ASKED.pop(session_id, None)

    # Normalize resume payload: resume_agent sends {"human_feedback": ["..."]},
    # a plain string is accepted defensively.
    if isinstance(feedback, dict):
        replies = feedback.get("human_feedback") or []
        reply_text = " ".join(str(r) for r in replies).strip()
    else:
        reply_text = str(feedback or "").strip()

    print(f"  [DEBUG] Resumed with reply: {reply_text}")

    # Record the Q/A pair in conversation history; make the reply the current
    # input so info_extractor extracts the newly provided details.
    # The extractor sees this transcript, so a bare answer ("CCC大樓業主")
    # lands in the field the question asked for.
    asked = ", ".join(_plain_label(f, "english") for f in (state.get("missing_fields") or [])) or "see question"
    update: dict = {
        "messages": [AIMessage(content=question), HumanMessage(content=reply_text or "")],
        "request_transcript": (state.get("request_transcript") or []) + [
            f"Assistant (asked for: {asked}): {question}",
            f"User: {reply_text}",
        ],
    }
    if reply_text:
        update["user_input"] = reply_text
    return update

# ----------------------------------------------- #
#               HELPER FUNCTION                   #
# ----------------------------------------------- #
def build_clarification_message(
    missing_fields: list[str],
    already_provided: dict = None,
    user_input: str = None,
    optional_fields: list[str] = None,
    reply_language: str | None = None,
) -> str:
    """Compose one compact, persona-toned ask for the missing fields.

    LLM-composed so the tone and language match the user's message; falls back
    to a deterministic one-liner on any failure — the interrupt must never crash.
    """
    optional_set = set(optional_fields or [])
    cache_key = (
        tuple(missing_fields),
        tuple(sorted(optional_set)),
        json.dumps(already_provided or {}, sort_keys=True, ensure_ascii=False, default=str),
        user_input or "",
        reply_language or "",
    )
    cached = _COMPOSE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    lang = reply_language or language.resolve(user_input or "")
    message = None
    try:
        # Plain words only (omni-staged.yaml entities[].label) — the LLM never
        # sees the field keys, so it can't echo them to the user.
        prompt = get_prompt("finance.clarifier",
            user_input=user_input or "(not available)",
            extracted_info=json.dumps(already_provided or {}, ensure_ascii=False, default=str),
            missing_fields="\n".join(
                f"- {_plain_label(f, lang, with_example=True)}"
                + (" (optional, may be skipped)" if f in optional_set else "")
                for f in missing_fields
            ),
            language_instruction=language.instruction(lang),
        )
        result = invoke_llm(prompt, ClarificationMessage, llm_model=workflow_model())
        if result.message and result.message.strip():
            message = result.message.strip()
    except Exception as e:
        print(f"  [WARN] Clarifier LLM compose failed, using fallback: {e}")

    if message is None:
        separator, question = missing_details_text(lang)
        fields = separator.join(_plain_label(f, lang) for f in missing_fields)
        message = question.format(fields=fields)

    if len(_COMPOSE_CACHE) >= _COMPOSE_CACHE_MAX:
        _COMPOSE_CACHE.pop(next(iter(_COMPOSE_CACHE)))
    _COMPOSE_CACHE[cache_key] = message
    return message


def _plain_label(field: str, lang: str | None, with_example: bool = False) -> str:
    """User-facing words for a missing field (omni-staged.yaml entities /
    field_labels) in `lang`; an unlabelled template field falls back to its key
    with spaces, which the prompt tells the LLM to put in natural words."""
    return field_label(field, lang, with_example) or field.replace("_", " ")
