"""
LLM-powered refinement of document numbering patterns based on user feedback.

Used in the feedback loop of the two-stage template creation pipeline:
  Stage 1: detect pattern  ->  user reviews  ->  (optional) refine with feedback
  Stage 2: continue full pipeline with confirmed pattern

The LLM receives the original example value, the current (possibly already
refined) pattern, the decomposed segments, and the user's natural-language
feedback. It returns a structured response with an updated pattern, segments,
and a short explanation of its understanding.
"""
from __future__ import annotations

import logging
from typing import List, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class RefinedSegment(BaseModel):
    """A single segment of a refined document number pattern."""
    role: str = Field(description="One of: prefix, year, sequence, job_ref, revision, custom")
    value: str = Field(default="", description="Literal value for prefix/custom segments (e.g. 'Q', 'INV'). Empty for dynamic segments.")
    padding: int = Field(default=0, description="Zero-padding width for numeric segments (e.g. 3 for '001'). 0 for non-numeric.")
    separator_after: str = Field(default="", description="Separator character after this segment (e.g. '-', '/', '.'). Empty if none.")


class RefinedNumbering(BaseModel):
    """Structured output from the numbering refinement LLM call."""
    format_pattern: str = Field(description="The refined format pattern string, e.g. 'Q-{job_ref}-{year}-{sequence:2d}'")
    segments: list[RefinedSegment] = Field(description="Decomposed segments of the refined pattern")
    explanation: str = Field(description="2-3 sentence explanation of the LLM's understanding of the pattern and what was changed")


NUMBERING_REFINEMENT_PROMPT = """\
You are a document numbering pattern expert. A user has reviewed an \
auto-detected pattern for their document numbers and provided feedback \
explaining what needs to change.

Your task: refine the pattern so that it correctly describes the example \
value while incorporating the user's feedback. Return the updated pattern, \
its decomposed segments, and a short explanation of your understanding.

## Segment Roles

- **prefix**: A fixed literal string that never changes (company code, doc type abbreviation).
  Examples: "Q", "INV", "PO", "JCP"
  Set `value` to the literal text. Multi-part prefixes like "Q-JCP" are TWO separate prefix segments.
- **year**: A calendar year value (2-digit like "25" or 4-digit like "2025").
  Set `padding` to the digit count (2 or 4).
- **sequence**: An auto-incrementing number (order number, serial number).
  Set `padding` to the digit count (e.g. 3 for "001", 1 for "1").
- **job_ref**: A project/job reference code that varies per document (mixed alpha+digits).
- **revision**: A revision/version counter, often preceded by "R" or "r".
  Set `padding` to the digit count.
- **custom**: Anything that doesn't fit the above categories.

## Pattern Syntax

- Literal text is written as-is (e.g., "Q", "INV", "-", "/")
- Dynamic placeholders use curly braces with optional padding:
  {{prefix}}          - Static prefix
  {{year}}            - Calendar year
  {{sequence:3d}}     - Sequence with zero-padding (3 digits)
  {{job_ref}}         - Job reference
  {{revision:2d}}     - Revision with zero-padding
  {{custom}}          - Custom segment
- Separators between segments: -  /  .

## Examples

Example value: "Q-2024-001"
Pattern: "Q-{{year}}-{{sequence:3d}}"
Segments: prefix "Q" sep "-", year (padding=4) sep "-", sequence (padding=3)

Example value: "INV-JCP-001"
Pattern: "INV-{{job_ref}}-{{sequence:3d}}"
Segments: prefix "INV" sep "-", job_ref sep "-", sequence (padding=3)

Example value: "PO/25/001-R02"
Pattern: "PO/{{year}}/{{sequence:3d}}-R{{revision:2d}}"
Segments: prefix "PO" sep "/", year (padding=2) sep "/", sequence (padding=3) sep "-", revision "R" (padding=2)

## Current State

Example value: {example_value}
Current pattern: {current_pattern}
Current segments: {current_segments}

{history_section}\
## User Feedback

{user_feedback}

## Instructions

1. Incorporate the user's feedback to fix the pattern.
2. Return the updated format_pattern, decomposed segments, and a 2-3 sentence \
explanation of your understanding. End the explanation by asking if this is correct.
3. The pattern MUST be compatible with the example value.
"""


# Maximum feedback iterations allowed per job to prevent abuse.
MAX_REFINEMENT_ITERATIONS = 5


def refine_numbering_pattern(
    example_value: str,
    current_pattern: str,
    current_segments: list[dict],
    user_feedback: str,
    refinement_history: Optional[List[dict]] = None,
) -> RefinedNumbering:
    """
    Use LLM to refine a numbering pattern based on user feedback.

    Args:
        example_value: The original document number string (e.g., "Q-JCP-001").
        current_pattern: The pattern being refined (e.g., "Q-{job_ref}-{sequence:3d}").
        current_segments: List of segment dicts with role, value, padding, separator_after.
        user_feedback: Natural-language description of what is wrong.
        refinement_history: Optional list of previous refinements for context.

    Returns:
        RefinedNumbering with format_pattern, segments, and explanation.

    Raises:
        ValueError: If required inputs are empty.
        RuntimeError: If LLM invocation fails.
    """
    if not example_value or not example_value.strip():
        raise ValueError("example_value is required for pattern refinement")
    if not current_pattern or not current_pattern.strip():
        raise ValueError("current_pattern is required for pattern refinement")
    if not user_feedback or not user_feedback.strip():
        raise ValueError("user_feedback is required for pattern refinement")

    # Build conversation history showing both user feedback AND LLM explanations
    history_section = ""
    if refinement_history:
        history_lines = ["## Previous Conversation\n"]
        for entry in refinement_history[-5:]:
            feedback_text = entry.get("feedback", "")
            explanation_text = entry.get("explanation", "")
            pattern_text = entry.get("pattern", "")
            history_lines.append(f"User: \"{feedback_text}\"")
            if explanation_text:
                history_lines.append(f"Assistant: {explanation_text}")
            if pattern_text:
                history_lines.append(f"  -> Pattern: \"{pattern_text}\"")
            history_lines.append("")
        history_section = "\n".join(history_lines) + "\n"

    # Format segments for the prompt
    segments_str = ", ".join(
        f"{s.get('role', 'unknown')}({s.get('value', '')!r}, pad={s.get('padding', 0)}, sep={s.get('separator_after', '')!r})"
        for s in current_segments
    ) if current_segments else "(none)"

    prompt = NUMBERING_REFINEMENT_PROMPT.format(
        example_value=example_value.strip(),
        current_pattern=current_pattern.strip(),
        current_segments=segments_str,
        history_section=history_section,
        user_feedback=user_feedback.strip(),
    )

    logger.info(
        "Refining numbering pattern: example=%s, current=%s, feedback=%s",
        example_value,
        current_pattern,
        user_feedback[:80],
    )

    try:
        from util_services.llm_wrapper import invoke_llm

        refined = invoke_llm(prompt=prompt, response_model=RefinedNumbering)

        logger.info("Refined pattern result: %s", refined.format_pattern)
        return refined

    except Exception as exc:
        logger.exception("LLM numbering refinement failed")
        raise RuntimeError(f"Pattern refinement failed: {exc}") from exc
