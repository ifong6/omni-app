"""Two-step tool loop: reasoning LLM picks a tool, then we execute it directly.

Drop-in replacement for the old ReAct agent. Same signature, same return format
({input, output, intermediate_steps}) so all handler call-sites stay unchanged.
"""

import json
from typing import List, Any, cast

from langchain_core.agents import AgentAction

from util_services.llm_wrapper import get_llm, workflow_model
from finance_agent.services.agent_models import AgentDecision
from util_services import entity_memory, language, progress


# ── Prompt builder ────────────────────────────────────────────────

def _build_tool_descriptions(tools: List[Any]) -> str:
    parts = []
    for t in tools:
        sig = ""
        if hasattr(t, "args_schema") and t.args_schema:
            fields = t.args_schema.schema().get("properties", {})
            sig = ", ".join(f"{k}: {v.get('type', 'any')}" for k, v in fields.items())
        parts.append(f"- {t.name}({sig}): {t.description}")
    return "\n".join(parts)


def _build_reasoning_prompt(
    tools: List[Any],
    user_input: str,
    history: list[tuple[str, str, str, str]],
) -> str:
    tool_desc = _build_tool_descriptions(tools)
    tool_names = ", ".join(t.name for t in tools)

    history_text = ""
    if history:
        lines = []
        for thought, tool_name, tool_input, observation in history:
            lines.append(f"Thought: {thought}")
            lines.append(f"Called: {tool_name}({tool_input})")
            lines.append(f"Result: {observation}")
        history_text = "\n".join(lines)

    return f"""You are a proactive finance assistant. You complete tasks by calling tools step by step, and you write answers in a warm, human tone.

Available tools:
{tool_desc}

Tool names: [{tool_names}]

{f"Steps taken so far:{chr(10)}{history_text}" if history_text else "No steps taken yet."}

Current task: {user_input}

Decide your next action:
1. Call a tool  -> set action="tool_call", provide tool_name (must be one of [{tool_names}]) and tool_input.
   Format tool_input to match the tool's documented input above:
   - Single value: the raw value ONLY, with NO surrounding quotes (e.g. 美高梅-頂燈支架計算 — not "美高梅-頂燈支架計算").
   - Multiple parameters: a JSON object (e.g. {{"job_no": "JCP-25-01-1", "is_revision": false}}).
2. Give final answer -> set action="final_answer", provide answer.

Never call a tool again with the same input hoping for a different result. If the task needs details
that are neither in the current task nor in the earlier conversation it includes, choose
action="final_answer" and ask the user for exactly what is missing.

When you choose action="final_answer":
- Reply ONLY in English or Traditional Chinese — never any other language. If the user's message is in Chinese, reply in Traditional Chinese; otherwise reply in English.
- Phrase the answer as a warm one-liner that confirms what was done and includes any identifier the tool returned (job number, quotation number, invoice number, etc.).
- Do NOT volunteer a next step or ask "would you like…" — the system appends that follow-up automatically. If you add your own follow-up, it will duplicate.

Think step by step in the "thought" field."""


# Bulky payload keys (rendered JSX, template schemas) stay in intermediate_steps
# for downstream formatters but are omitted from the LLM-facing observation —
# echoing a whole template into the reasoning prompt bloats it past usefulness.
_OBSERVATION_OMITTED_KEYS = ("jsx_code", "schema", "data")


def _to_observation(raw_result: Any) -> str:
    if isinstance(raw_result, dict):
        compact = {
            k: ("<omitted from observation>" if k in _OBSERVATION_OMITTED_KEYS and v else v)
            for k, v in raw_result.items()
        }
        return str(compact)
    return str(raw_result)


# ── Core loop ─────────────────────────────────────────────────────

def invoke_react_agent(
    tools: List[Any],
    user_input: str,
    verbose: bool = True,
    handle_parsing_errors: bool = True,
    max_iterations: int = 8,
    return_intermediate_steps: bool = True,
    llm_model: str | None = None,
    session_id: str | None = None,
) -> Any:
    """Two-step tool loop replacing the old ReAct agent.

    Same signature and return format so all callers (job_crud_handler,
    quotation_crud_handler) work unchanged.

    Returns:
        dict with keys: input, output, intermediate_steps
    """
    llm = get_llm(llm_model or workflow_model())
    structured_llm = llm.with_structured_output(AgentDecision)

    tool_map = {t.name: t for t in tools}
    history: list[tuple[str, str, str, str]] = []
    intermediate_steps: list[tuple[AgentAction, Any]] = []
    # Guard against the agent repeating the same non-progressing tool call
    # (e.g. a lookup that keeps returning "not found") until it exhausts every
    # iteration. Track (tool_name, tool_input) pairs already tried.
    seen_calls: set[tuple[str, str]] = set()
    repeats = 0

    # Entities this conversation is already working on, so "this job" / "that
    # quotation" / "all of them" resolve without another lookup.
    agent_input = user_input + entity_memory.prompt_hint(entity_memory.get(session_id))

    for iteration in range(max_iterations):
        # ── Step 1: Ask LLM what to do ───────────────────────────
        prompt = _build_reasoning_prompt(tools, agent_input, history)
        try:
            decision = cast(AgentDecision, structured_llm.invoke(prompt))
        except Exception as e:
            if verbose:
                print(f"[AGENT] LLM reasoning error (iter {iteration}): {e}")
            return {
                "input": user_input,
                "output": f"Agent reasoning failed: {e}",
                "intermediate_steps": intermediate_steps,
            }

        if verbose:
            print(f"\n[AGENT] Iteration {iteration + 1}")
            print(f"  Thought: {decision.thought}")
            print(f"  Action:  {decision.action}")

        # ── Final answer? ────────────────────────────────────────
        if decision.action == "final_answer":
            answer = decision.answer or decision.thought
            if verbose:
                print(f"  Answer:  {answer}")
            return {
                "input": user_input,
                "output": answer,
                "intermediate_steps": intermediate_steps,
            }

        # ── Step 2: Execute tool directly ────────────────────────
        tool_name = decision.tool_name or ""
        tool_input = decision.tool_input or ""
        # Multi-param and batch calls arrive as a dict or list (per the schema) —
        # serialize to a JSON string, since these are single-input Tools whose
        # functions do their own JSON parsing (parse_tool_input / _ensure_list).
        if isinstance(tool_input, (dict, list)):
            tool_input = json.dumps(tool_input, ensure_ascii=False)

        # Repeat-call guard: the same tool with the same input won't produce a
        # new result. The first repeat is not executed — the agent is told to
        # answer from the result it already has; a second repeat stops the loop.
        call_key = (tool_name, str(tool_input))
        if call_key in seen_calls:
            repeats += 1
            if verbose:
                print(f"  [AGENT] Repeated call {tool_name}({tool_input}) — repeat #{repeats}.")
            if repeats > 1:
                # Only a job/client lookup failing means the name didn't match; anything
                # else means the request lacked details — don't blame the client/job.
                lookup = "job_no_by" in tool_name or "client" in tool_name
                return {
                    "input": user_input,
                    "output": (
                        "I couldn't complete that — the same lookup returned no new "
                        "result. Please double-check the client or project name, or "
                        "provide the job number directly."
                        if lookup else
                        "I couldn't finish this change because I didn't have all the details. "
                        "Please tell me exactly what to add or change (e.g. the item, its price and unit)."
                    ),
                    "intermediate_steps": intermediate_steps,
                }
            history.append((
                decision.thought, tool_name, tool_input,
                "(Not run again: you already called this tool with this exact input — "
                "its result is above. Use it and give your final_answer now, or call a "
                "different tool/input if something is genuinely missing.)",
            ))
            continue
        seen_calls.add(call_key)

        progress.step(session_id, f"tool:{tool_name}")
        if tool_name not in tool_map:
            raw_result = f"Error: tool '{tool_name}' not found. Available: {list(tool_map.keys())}"
            observation = raw_result
            if verbose:
                print(f"  {observation}")
        else:
            tool = tool_map[tool_name]
            try:
                # Always pass raw string to LangChain Tool.invoke().
                # These tools (Tool, not StructuredTool) have their own
                # internal JSON parsing (parse_tool_input / _ensure_list).
                # Passing parsed dicts/lists causes "too many arguments"
                # or "'list' has no attribute 'values'" errors.
                token = language.set_active_session(session_id)
                try:
                    raw_result = tool.invoke(tool_input)
                finally:
                    language.reset_active_session(token)
                observation = _to_observation(raw_result)
                # Remember jobs/quotations/invoices/receipts this run touched
                # (memory key `finance_entities`, util_services/entity_memory.py).
                entity_memory.capture(session_id, raw_result)
            except Exception as e:
                raw_result = f"Tool error: {e}"
                observation = raw_result

            if verbose:
                print(f"  Tool:    {tool_name}({tool_input})")
                print(f"  Result:  {observation[:300]}")

        # ── Step 3: Record history ───────────────────────────────
        # History (LLM-facing) gets the stringified observation; intermediate
        # steps keep the RAW result so downstream formatters (e.g.
        # format_quotation_response) can read dict payloads.
        history.append((decision.thought, tool_name, tool_input, observation))
        intermediate_steps.append((
            AgentAction(tool=tool_name, tool_input=tool_input, log=decision.thought),
            raw_result,
        ))

    # Max iterations exhausted
    if verbose:
        print(f"\n[AGENT] Max iterations ({max_iterations}) reached.")
    return {
        "input": user_input,
        "output": "Max iterations reached without final answer.",
        "intermediate_steps": intermediate_steps,
    }
