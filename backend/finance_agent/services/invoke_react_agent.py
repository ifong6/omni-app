"""Two-step tool loop: reasoning LLM picks a tool, then we execute it directly.

Drop-in replacement for the old ReAct agent. Same signature, same return format
({input, output, intermediate_steps}) so all handler call-sites stay unchanged.
"""

from typing import List, Any, cast

from langchain_core.agents import AgentAction

from util_services.llm_wrapper import get_llm
from finance_agent.services.agent_models import AgentDecision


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

    return f"""You are an assistant that completes tasks by calling tools step by step.

Available tools:
{tool_desc}

Tool names: [{tool_names}]

{f"Steps taken so far:{chr(10)}{history_text}" if history_text else "No steps taken yet."}

Current task: {user_input}

Decide your next action:
1. Call a tool  -> set action="tool_call", provide tool_name (must be one of [{tool_names}]) and tool_input (valid JSON string).
2. Give final answer -> set action="final_answer", provide answer.

Think step by step in the "thought" field."""


# ── Core loop ─────────────────────────────────────────────────────

def invoke_react_agent(
    tools: List[Any],
    user_input: str,
    verbose: bool = True,
    handle_parsing_errors: bool = True,
    max_iterations: int = 8,
    return_intermediate_steps: bool = True,
    llm_model: str | None = None,
) -> Any:
    """Two-step tool loop replacing the old ReAct agent.

    Same signature and return format so all callers (job_crud_handler,
    quotation_crud_handler, company_crud_handler) work unchanged.

    Returns:
        dict with keys: input, output, intermediate_steps
    """
    llm = get_llm(llm_model)
    structured_llm = llm.with_structured_output(AgentDecision)

    tool_map = {t.name: t for t in tools}
    history: list[tuple[str, str, str, str]] = []
    intermediate_steps: list[tuple[AgentAction, Any]] = []

    for iteration in range(max_iterations):
        # ── Step 1: Ask LLM what to do ───────────────────────────
        prompt = _build_reasoning_prompt(tools, user_input, history)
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

        if tool_name not in tool_map:
            observation = f"Error: tool '{tool_name}' not found. Available: {list(tool_map.keys())}"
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
                observation = str(tool.invoke(tool_input))
            except Exception as e:
                observation = f"Tool error: {e}"

            if verbose:
                print(f"  Tool:    {tool_name}({tool_input})")
                print(f"  Result:  {observation[:300]}")

        # ── Step 3: Record history ───────────────────────────────
        history.append((decision.thought, tool_name, tool_input, observation))
        intermediate_steps.append((
            AgentAction(tool=tool_name, tool_input=tool_input, log=decision.thought),
            observation,
        ))

    # Max iterations exhausted
    if verbose:
        print(f"\n[AGENT] Max iterations ({max_iterations}) reached.")
    return {
        "input": user_input,
        "output": "Max iterations reached without final answer.",
        "intermediate_steps": intermediate_steps,
    }
