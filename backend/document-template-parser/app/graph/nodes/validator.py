import logging
from typing import List
from bs4 import BeautifulSoup
from app.graph.state import DocumentState
from app.services.llm_client import invoke_llm
from app.prompts.templater_prompts import FIXER_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


def _validate_html(html: str) -> List[str]:
    """Parse HTML with BeautifulSoup and return a list of structural errors."""
    errors: List[str] = []

    soup = BeautifulSoup(html, "html.parser")

    # Check for unclosed tags by comparing raw vs parsed output length
    reparsed = str(soup)
    if abs(len(reparsed) - len(html)) > len(html) * 0.1:
        errors.append("HTML structure significantly changed after re-parse — possible unclosed tags.")

    # Check that a <tbody> exists if a <table> is present
    tables = soup.find_all("table")
    for i, table in enumerate(tables):
        if table.find("thead") and not table.find("tbody"):
            errors.append(f"Table {i + 1}: has <thead> but missing <tbody>.")

    # Check for empty required sections
    doc_page = soup.find(class_="document-page")
    if not doc_page:
        errors.append("Missing wrapping <div class='document-page'>.")

    return errors


def validator_node(state: DocumentState) -> dict:
    """Validate the assembled HTML for syntax errors."""
    final_html = state.get("final_html", "")
    logger.info("[validator] Checking HTML syntax...")

    errors = _validate_html(final_html)

    if errors:
        logger.warning(f"[validator] Found {len(errors)} error(s): {errors}")
    else:
        logger.info("[validator] HTML is valid.")

    return {"errors": errors}


def fixer_node(state: DocumentState) -> dict:
    """Attempt to fix HTML errors found by the validator via LLM."""
    final_html = state.get("final_html", "")
    errors = state.get("errors", [])

    logger.info(f"[fixer] Attempting to fix {len(errors)} error(s)...")

    user_content = (
        f"Errors found:\n"
        + "\n".join(f"- {e}" for e in errors)
        + f"\n\nHTML to fix:\n{final_html}"
    )
    fixed_html = invoke_llm(FIXER_SYSTEM_PROMPT, user_content)
    return {"final_html": fixed_html, "errors": []}
