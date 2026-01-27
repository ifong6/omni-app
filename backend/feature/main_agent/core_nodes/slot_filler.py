from ..config.MainFlowState import MainFlowState


def slot_filler_node(state: MainFlowState):
    """
    目的：补字段阶段不再重新 classifier。
    - 直接把 identified_agents 固定为 active_agent（上轮 validator 决定的 agent）
    - 不抛异常，只 return state patch
    """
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
