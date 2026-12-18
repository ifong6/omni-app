"""Proactive next-step composer.

Appends a one-line nudge to the assistant's success message, steering the user
toward the next natural pipeline step:
    job:create      → suggest a quotation
    quotation:create / quotation:copy → suggest an invoice
    invoice:create  → suggest a payment/receipt

Deterministic (no LLM) so it's fast, testable, and can't hallucinate.
"""

import re
from typing import Optional


# Job numbers are pattern-driven per workspace (e.g. "JCP-26-04-1"), so match
# a prefix + 2-4 short segments rather than a fixed shape.
_JOB_NO_RE = re.compile(r"\b[A-Z]{2,5}-\d{2,4}(?:-\w{1,6}){1,3}\b")
# Quotation numbers wrap a job-like number, e.g. "Q-JCP-25-01-q1".
_QUO_NO_RE = re.compile(r"\bQ-[A-Z]{2,5}(?:-\w{1,6}){1,4}\b")
_INV_NO_RE = re.compile(r"\bINV-[A-Z0-9-]+\b", re.IGNORECASE)

# The final answer is LLM-phrased, so gate on failure markers rather than
# trying to enumerate every success phrasing.
_FAILURE_KWS = (
    "error",
    "failed",
    "failure",
    "unable",
    "couldn't",
    "could not",
    "try again",
    "max iterations",
    "not found",
    "missing",
    "cancelled",
    "nothing was created",
)

_CREATE_INTENTS = ("job:create", "quotation:create", "quotation:copy", "invoice:create")


def derive_next_step(
    intents: Optional[list[str]], base_message: str
) -> Optional[dict]:
    """Structured next pipeline step implied by the completed action, or None.

    Returns {"task": "quotation"|"invoice"|"payment", "reference": <id or None>}.
    This is the machine-readable twin of compose_followup's user-facing text, so
    the orchestrator can persist the offer and resolve a later "yes" against it.
    """
    if not intents or not base_message:
        return None

    lower = base_message.lower()
    if any(kw in lower for kw in _FAILURE_KWS):
        return None

    # Multi-intent requests (e.g. job + quotation in one message) run handlers
    # in sequence — nudge toward the step after the furthest one completed.
    intent = next((i for i in reversed(intents) if i in _CREATE_INTENTS), None)

    if intent == "job:create":
        m = _JOB_NO_RE.search(base_message)
        return {"task": "quotation", "reference": m.group(0) if m else None}

    if intent in ("quotation:create", "quotation:copy"):
        m = _QUO_NO_RE.search(base_message) or _JOB_NO_RE.search(base_message)
        return {"task": "invoice", "reference": m.group(0) if m else None}

    if intent == "invoice:create":
        m = _INV_NO_RE.search(base_message)
        return {"task": "payment", "reference": m.group(0) if m else None}

    return None


_FOLLOWUP_TEXT = {
    "quotation": ("Want me to draft a quotation for {ref} next?", "this job"),
    "invoice": ("Ready to issue an invoice for {ref}?", "this quotation"),
    "payment": (
        "Would you like to record a payment or receipt against {ref}?",
        "this invoice",
    ),
}


def compose_followup(intents: Optional[list[str]], base_message: str) -> Optional[str]:
    """Return a one-line proactive nudge for the next pipeline step, or None."""
    step = derive_next_step(intents, base_message)
    if not step:
        return None
    template, fallback = _FOLLOWUP_TEXT[step["task"]]
    return template.format(ref=step["reference"] or fallback)
