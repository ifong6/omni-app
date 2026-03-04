from ..state.agent_orchestrator_state import AgentOrchestratorState


def slot_filler_node(state: AgentOrchestratorState):
    """
    Fills missing slots during clarification flow without re-classifying agents.

    Purpose: When user provides missing info, skip agent_classifier and route
    directly back to the active agent that requested clarification.

    Contract:
    - Reads: active_agent, needs_clarification
    - Writes: identified_agents, needs_clarification, missing_fields, clarification_questions
    - Routes to: (next node in pipeline - typically orchestrator_agent)
    """
    try:
        print("[invoke][node][slot_filler_node]")
        active_agent = getattr(state, "active_agent", None)

        if not active_agent:
            # 极端情况：needs_clarification=True 但没有 active_agent
            # 让它回到正常流程（下一步会走 intent_analyzer）
            return {
                "needs_clarification": False,
                "missing_fields": [],
                "clarification_questions": [],
                "identified_agents": [],
            }

        # ✅ 核心：跳过 classifier，直接指定要跑哪个 agent
        return {
            "identified_agents": [active_agent],
            # 注意：这里不要把 needs_clarification 强行设 False
            # 因为是否补齐由 worker + validator 决定（validator 会更新成 True/False）
        }
    except Exception as e:
        print(f"[error][node][slot_filler_node] {str(e)}")
        return {
            "needs_clarification": False,
            "missing_fields": [],
            "clarification_questions": [],
            "identified_agents": [],
        }
