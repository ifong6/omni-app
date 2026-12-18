from ..state.agent_orchestrator_state import AgentOrchestratorState
from ..prompts.intent_analyzer_prompt_template import IntentClassifierOutput
from util_services.prompt_registry import get_prompt, render_core_intents, trace
from util_services.conversation_memory import format_history, get_history
from util_services.llm_wrapper import invoke_llm, workflow_model
from util_services import language


# Action/command verbs that signal a NEW task rather than acceptance of the
# pending offer. Kept in sync with the prompt's OVERRIDE rule; acts as a
# deterministic backstop so a borderline "add ... 2000 mop" can never be
# mis-carried into the offered step even if the classifier slips.
_NEW_TASK_VERBS = (
    "add", "update", "change", "modify", "edit", "remove", "delete",
    "create", "issue", "draft", "generate", "make", "revise",
    "加", "新增", "增加", "加多", "更新", "修改", "刪除", "移除", "建立", "開立", "開",
)


def _indent(text: str, pad: str) -> str:
    """Indent continuation lines so a multi-line block stays inside its prompt section."""
    return text.replace("\n", "\n" + pad)


def _mentions_new_task(user_input: str) -> bool:
    text = (user_input or "").lower()
    return any(verb in text for verb in _NEW_TASK_VERBS)


def _format_pending_context(pending: dict | None) -> str:
    """Render the pending follow-up (if any) as a prompt block the classifier
    can weigh when the next message is an affirmation or bare details."""
    if not pending or not pending.get("reference"):
        return "No pending follow-up."
    return (
        "=== PENDING FOLLOW-UP (offered to the user last turn) ===\n"
        f"The assistant offered to create a {pending.get('task')} for "
        f"{pending.get('reference')}. The user's message this turn may be "
        "accepting this offer."
    )


def intent_analyzer_node(state: AgentOrchestratorState):
    """
    Entry point that classifies user intent from natural language input.

    Contract:
    - Reads: user_input
    - Writes: intents, messages, [early exit: final_response, routed_agents, no_subagent_needed]
    - Routes to: knowledge_agent | agent_classifier | response_generator
    """
    try:
        print("[invoke][node][intent_analyzer_node]")
        print(f"  [DEBUG] User input: {state.user_input}")

        pending = state.pending_next_step
        pending_context = _format_pending_context(pending)

        prompt = get_prompt(
            "core.intent_analyzer",
            conversation_history=_indent(format_history(state.session_id), "        "),
            user_input=state.user_input,
            pending_context=pending_context,
            allowed_intents=render_core_intents("    "),
            language_instruction=language.instruction(language.reply_language(state.session_id, state.user_input)),
        )

        parsed_response = invoke_llm(prompt, IntentClassifierOutput, llm_model=workflow_model())
        print(f"  [DEBUG] Detected intents: {parsed_response.intents}")
        intents = parsed_response.intents
        messages = parsed_response.messages
        trace("core.intent", input=state.user_input, intents=intents,
              continues_pending=parsed_response.continues_pending_step,
              memory_msgs=len(get_history(state.session_id)))

        # Context-carry: the user accepted the follow-up we offered last turn
        # ("sure" / bare details). Route to the offered action and enrich
        # user_input with the reference the LLM would otherwise have lost.
        # Backstop: an add/update/change-style verb means a NEW task, so never
        # carry it into the offer even if the classifier flagged acceptance.
        if pending and parsed_response.continues_pending_step and _mentions_new_task(state.user_input):
            print("  [DEBUG] Overriding pending-step carry: message names a new task")
        elif pending and parsed_response.continues_pending_step:
            print(f"  [DEBUG] Continuing pending step: {pending}")
            enriched = (
                f"[Continuing pending action: {pending['task']} for "
                f"{pending['reference']}]\n{state.user_input}"
            )
            return {
                "intents": [pending["intent"]],
                "messages": messages,
                "user_input": enriched,
            }

        if not intents or "UNCLEAR" in intents:
            intents = ["UNCLEAR"]

        # For intents that route directly to END, set final_response
        early_exit_intents = {"GREETING", "CLOSING_FAREWELL", "UNCLEAR"}
        if early_exit_intents.intersection(intents) and not {"CALL_FINANCE_AGENT", "CALL_HR_AGENT", "FINANCE_TASK_OPTIONS", "HR_TASK_OPTIONS"}.intersection(intents):
            return {
                "intents": intents,
                "messages": messages,
                "routed_agents": [],
                "no_subagent_needed": True,
                "final_response": {
                    "status": "success",
                    "messages": messages,
                    "flag": {
                        "routed_agents": [],
                        "no_subagent_needed": True,
                    },
                },
            }

        return {
            "intents": intents,
            "messages": messages,
        }

    except Exception as e:
        print(f"[error][node][intent_analyzer_node] {str(e)}")
        return {
            "messages": [{"type": "ai", "content": f"Error: {str(e)}"}],
        }
