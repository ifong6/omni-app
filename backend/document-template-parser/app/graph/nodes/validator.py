import logging
import re
from typing import List

from bs4 import BeautifulSoup

from app.graph.DocumentState import DocumentState
from app.prompts.fixer_system_prompt import FIXER_SYSTEM_PROMPT, FixerOutput
from app.services.llm_client import invoke_llm

logger = logging.getLogger(__name__)


def _state_get(state: DocumentState, key: str, default=None):
    if isinstance(state, dict):
        return state.get(key, default)
    return getattr(state, key, default)


def _validate_html(html: str) -> List[str]:
    """Parse HTML with BeautifulSoup and return structural validation errors."""
    errors: List[str] = []
    if not html or not html.strip():
        return ["Empty HTML document."]

    soup = BeautifulSoup(html, "html.parser")

    # Explicit imbalance checks for common container tags.
    for tag in ("div", "table", "thead", "tbody", "tr", "td", "th"):
        opens = len(re.findall(fr"<\s*{tag}\b", html, flags=re.IGNORECASE))
        closes = len(re.findall(fr"<\s*/\s*{tag}\s*>", html, flags=re.IGNORECASE))
        if opens != closes:
            errors.append(f"Unbalanced <{tag}> tags: open={opens}, close={closes}.")

    # Required assembly wrapper.
    if not soup.find(class_="document-page"):
        errors.append("Missing wrapping <div class='document-page'>.")

    # Table structure checks.
    tables = soup.find_all("table")
    for i, table in enumerate(tables, start=1):
        if table.find("thead") and not table.find("tbody"):
            errors.append(f"Table {i}: has <thead> but missing <tbody>.")

    return errors


def validator_node(state: DocumentState) -> dict:
    """Validate assembled HTML and return list of structural errors."""
    final_html = _state_get(state, "final_html", "")
    fix_attempts = int(_state_get(state, "fix_attempts", 0) or 0)
    logger.info("[validator] Checking HTML syntax...")

    errors = _validate_html(final_html)
    if errors:
        logger.warning("[validator] Found %s error(s): %s", len(errors), errors)
    else:
        logger.info("[validator] HTML is valid.")

    return {"errors": errors, "fix_attempts": fix_attempts}


def fixer_node(state: DocumentState) -> dict:
    """Fix structural HTML issues via LLM when validator returns errors."""
    final_html = _state_get(state, "final_html", "")
    errors = _state_get(state, "errors", []) or []
    fix_attempts = int(_state_get(state, "fix_attempts", 0) or 0)
    max_fix_attempts = int(_state_get(state, "max_fix_attempts", 3) or 3)

    if not errors:
        return {"final_html": final_html, "errors": [], "fix_attempts": fix_attempts}

    if fix_attempts >= max_fix_attempts:
        logger.warning(
            "[fixer] Reached max fix attempts (%s). Returning best-effort HTML.",
            max_fix_attempts,
        )
        return {"final_html": final_html, "errors": errors, "fix_attempts": fix_attempts}

    next_attempt = fix_attempts + 1
    logger.info(
        "[fixer] Attempting to fix %s error(s)... attempt %s/%s",
        len(errors),
        next_attempt,
        max_fix_attempts,
    )

    prompt = FIXER_SYSTEM_PROMPT.format(
        errors="\n".join(f"- {e}" for e in errors),
        html_content=final_html,
    )
    response = invoke_llm(prompt, FixerOutput)
    return {"final_html": response.fixed_html, "errors": [], "fix_attempts": next_attempt}
