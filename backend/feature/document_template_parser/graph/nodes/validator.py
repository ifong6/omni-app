import json
import logging
import re
from typing import List

from bs4 import BeautifulSoup

from feature.document_template_parser.graph.DocumentState import DocumentState
from feature.document_template_parser.graph.validation_rubric import evaluate_html_rubric
from feature.document_template_parser.prompts.fixer_prompt import FIXER_SYSTEM_PROMPT, FixerOutput
from feature.document_template_parser.services.llm_client import invoke_llm

logger = logging.getLogger(__name__)
_VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
_TAG_TOKEN_RE = re.compile(r"<\s*(/?)\s*([a-zA-Z][\w:-]*)\b([^>]*)>", re.IGNORECASE)
_HTML_WRAPPER_RE = re.compile(r"<\s*(html|head|body)\b", re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"```")


def _state_get(state: DocumentState, key: str, default=None):
    if isinstance(state, dict):
        return state.get(key, default)
    return getattr(state, key, default)


def _collect_tag_mismatches(html: str) -> list[dict]:
    """Return per-tag open/close count mismatches."""
    mismatches: list[dict] = []

    open_counts: dict[str, int] = {}
    close_counts: dict[str, int] = {}
    for match in _TAG_TOKEN_RE.finditer(html):
        token = match.group(0).strip()
        if token.startswith("<!") or token.startswith("<?"):
            continue

        slash, tag_name, tail = match.groups()
        tag_name = tag_name.lower()
        if tag_name in _VOID_TAGS:
            continue

        if slash:
            close_counts[tag_name] = close_counts.get(tag_name, 0) + 1
            continue

        is_self_closing = tail.strip().endswith("/")
        if not is_self_closing:
            open_counts[tag_name] = open_counts.get(tag_name, 0) + 1

    for tag in sorted(set(open_counts) | set(close_counts)):
        opens = open_counts.get(tag, 0)
        closes = close_counts.get(tag, 0)
        if opens != closes:
            mismatches.append({"tag": tag, "open": opens, "close": closes})

    return mismatches


def _validate_html(
    html: str, header_html: str = "", body_html: str = "", footer_html: str = ""
) -> tuple[List[str], dict]:
    """Parse HTML and return structural validation errors with diagnostics."""
    errors: List[str] = []
    diagnostics: dict = {
        "final_html": {},
        "sections": {},
        "rubric": {},
    }
    if not html or not html.strip():
        return ["Empty HTML document."], diagnostics

    soup = BeautifulSoup(html, "html.parser")

    # Final-document diagnostics.
    final_tag_mismatches = _collect_tag_mismatches(html)
    diagnostics["final_html"] = {
        "length": len(html),
        "tag_mismatches": final_tag_mismatches,
        "document_page_present": bool(soup.find(class_="document-page")),
        "contains_code_fence": bool(_CODE_FENCE_RE.search(html)),
    }

    # Required assembly wrapper.
    if not soup.find(class_="document-page"):
        errors.append("Missing wrapping <div class='document-page'>.")

    # Table structure checks.
    table_issues: list[str] = []
    tables = soup.find_all("table")
    for i, table in enumerate(tables, start=1):
        if table.find("thead") and not table.find("tbody"):
            issue = f"Table {i}: has <thead> but missing <tbody>."
            table_issues.append(issue)
            errors.append(issue)
    diagnostics["final_html"]["table_issues"] = table_issues

    # Section-level diagnostics to identify which node output is malformed.
    section_html = {
        "header_html": header_html or "",
        "body_html": body_html or "",
        "footer_html": footer_html or "",
    }
    for section_name, fragment in section_html.items():
        tag_mismatches = _collect_tag_mismatches(fragment)
        section_diag = {
            "length": len(fragment),
            "contains_code_fence": bool(_CODE_FENCE_RE.search(fragment)),
            "contains_document_wrapper": bool(_HTML_WRAPPER_RE.search(fragment)),
            "tag_mismatches": tag_mismatches,
        }
        diagnostics["sections"][section_name] = section_diag

        if section_diag["contains_code_fence"]:
            errors.append(f"{section_name} contains markdown code fences.")
        if section_diag["contains_document_wrapper"]:
            errors.append(f"{section_name} unexpectedly contains <html>/<head>/<body> wrapper tags.")
        for mismatch in tag_mismatches:
            errors.append(
                f"{section_name} has unbalanced <{mismatch['tag']}> tags: "
                f"open={mismatch['open']}, close={mismatch['close']}."
            )

    rubric_report, rubric_issues = evaluate_html_rubric(soup, final_tag_mismatches)
    diagnostics["rubric"] = rubric_report
    for issue in rubric_issues:
        if issue not in errors:
            errors.append(issue)

    diagnostics["error_count"] = len(errors)
    diagnostics["errors"] = errors
    return errors, diagnostics


def validator_node(state: DocumentState) -> dict:
    """Validate assembled HTML and return list of structural errors."""
    try:
        print("[invoke][node][validator_node]")
        final_html = _state_get(state, "final_html", "")
        header_html = _state_get(state, "header_html", "")
        body_html = _state_get(state, "body_html", "")
        footer_html = _state_get(state, "footer_html", "")
        logger.info("[validator] Checking HTML syntax...")

        errors, validation_report = _validate_html(
            final_html,
            header_html=header_html,
            body_html=body_html,
            footer_html=footer_html,
        )
        if errors:
            logger.warning("[validator] Found %s error(s): %s", len(errors), errors)
            logger.warning(
                "[validator] validation_report=%s",
                json.dumps(validation_report, ensure_ascii=False),
            )
        else:
            logger.info("[validator] HTML is valid.")

        return {
            "validator_flag": bool(errors),
            "errors": errors,
            "validation_report": validation_report,
        }
    except Exception as e:
        print(f"[error][node][validator_node] {str(e)}")
        raise e


def fixer_node(state: DocumentState) -> dict:
    """Fix structural HTML issues via LLM when validator returns errors."""
    try:
        print("[invoke][node][fixer_node]")
        final_html = _state_get(state, "final_html", "")
        validator_flag = bool(_state_get(state, "validator_flag", False))
        errors = _state_get(state, "errors", []) or []
        fix_attempts = int(_state_get(state, "fix_attempts", 0) or 0)
        validation_report = _state_get(state, "validation_report", {}) or {}

        if not validator_flag or not errors:
            return {
                "final_html": final_html,
                "validator_flag": False,
                "errors": [],
                "last_fix_errors": [],
                "validation_report": validation_report,
            }

        logger.info("[fixer] Attempting to fix %s error(s)...", len(errors))

        prompt = FIXER_SYSTEM_PROMPT.format(
            errors="\n".join(f"- {e}" for e in errors),
            diagnostics=json.dumps(validation_report, ensure_ascii=False, indent=2),
            html_content=final_html,
        )
        response = invoke_llm(prompt, FixerOutput)
        return {
            "final_html": response.fixed_html,
            "validator_flag": False,
            "errors": [],
            "fix_attempts": fix_attempts + 1,
            "last_fix_errors": errors,
            "validation_report": validation_report,
        }
    except Exception as e:
        print(f"[error][node][fixer_node] {str(e)}")
        raise e
