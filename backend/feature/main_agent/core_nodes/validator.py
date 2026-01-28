from ..config.MainFlowState import MainFlowState
from ..utils.log import get_logger

log = get_logger(__name__)


def validator_node(state: MainFlowState):
    agent_responses = state.agent_responses_summary or {}

    for agent_name, resp in agent_responses.items():
        if not isinstance(resp, dict):
            continue

        mf = resp.get("missing_fields") or []
        needs = resp.get("needs_clarification") is True or (isinstance(mf, list) and len(mf) > 0)
        if not needs:
            continue

        # 去重（保持顺序）
        dedup = []
        if isinstance(mf, list):
            seen = set()
            for f in mf:
                if f not in seen:
                    seen.add(f)
                    dedup.append(f)

        questions = resp.get("clarification_questions")
        if not isinstance(questions, list) or not questions:
            questions = [f"请提供：{f}" for f in dedup] if dedup else ["请补充必要信息。"]

        log.info(f"[validator] needs_clarification from {agent_name}: {dedup}")

        return {
            "needs_clarification": True,
            "missing_fields": dedup,
            "clarification_questions": questions,
            "active_agent": agent_name,
            "active_intent": resp.get("intent"),
            "active_patch": resp.get("patch"),
            "next_action": "clarifier",
        }

    return {
        "needs_clarification": False,
        "next_action": "aggregation_agent",
    }
