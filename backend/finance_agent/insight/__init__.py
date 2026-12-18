"""Insight Agent — what a report's numbers MEAN for the business, and what to do next.

    card spec --Python (signals.py)------> signals: the ratios an accountant checks, every number formatted
    signals   --YAML thresholds (agent)--> a tone per signal -> the urgency (what the coach leads with; never shown)
    signals   --LLM (finance.insight)----> a coach's take: one sentence on what it means + 2–3 paths with their
                                           likely effects (chips from a Python-built menu) + one question;
                                           the owner decides
    reply     --Python (agent.problems)--> numbers from the facts only, no advice words, right language
    follow-up --LLM (finance.coach_chat)-> the owner keeps talking to the coach about the same card

Same split as the report engine: Python decides every number; the LLM explains and never instructs.
Config: omni-staged.yaml -> insights (lenses, thresholds, playbooks, action labels) and
prompts.finance.insight (the management-accountant persona).

Entry points:
    lens_for(spec)              -> lens id or None   (cheap; no LLM — report_engine marks cards with it)
    generate(spec, lang, said)  -> insight block or None   (POST /agent/report-insight)
    coach_reply(spec, lang, message, history) -> reply / {"handoff": True} / None   (POST /agent/coach-chat)
"""

from finance_agent.insight.select import lens_for

__all__ = ["lens_for", "generate", "coach_reply"]


def generate(*args, **kwargs):
    from finance_agent.insight.agent import generate as _generate   # imports the report engine
    return _generate(*args, **kwargs)


def coach_reply(*args, **kwargs):
    from finance_agent.insight.agent import coach_reply as _coach_reply
    return _coach_reply(*args, **kwargs)
