"""Rubric checks derived from common-webpage-errors.md."""

import re
from typing import Any
from bs4 import BeautifulSoup, Tag

RUBRIC_REFERENCE = "common-webpage-errors.md"

_BLOCK_TAGS = {
    "address",
    "article",
    "aside",
    "blockquote",
    "details",
    "dialog",
    "div",
    "dl",
    "fieldset",
    "figcaption",
    "figure",
    "footer",
    "form",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "hr",
    "main",
    "nav",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "ul",
}
_NAMELESS_INPUT_TYPES_OK = {"button", "submit", "reset", "image"}
_VIEWPORT_NAME_RE = re.compile(r"^viewport$", re.IGNORECASE)

_SKIPPED_CHECKS = [
    {
        "check_id": "css.specificity_fights",
        "reason": "Requires stylesheet cascade/runtime context.",
    },
    {
        "check_id": "css.box_model_surprises",
        "reason": "Requires rendered layout metrics.",
    },
    {
        "check_id": "css.flexbox_grid_misconfig",
        "reason": "Requires rendered layout metrics.",
    },
    {
        "check_id": "css.absolute_positioning_parent",
        "reason": "Requires rendered layout/context.",
    },
    {
        "check_id": "css.overflow_stacking_issues",
        "reason": "Requires rendered z-index/stacking behavior.",
    },
    {
        "check_id": "css.unit_mistakes",
        "reason": "Requires viewport and parent computed dimensions.",
    },
    {
        "check_id": "css.typos_invalid_values",
        "reason": "Requires CSS parser and full stylesheet scope.",
    },
    {
        "check_id": "js.null_undefined_dom_references",
        "reason": "Runtime behavior; this pipeline generates static HTML only.",
    },
    {
        "check_id": "js.event_listener_timing",
        "reason": "Runtime behavior; no event lifecycle simulation.",
    },
    {
        "check_id": "js.async_race_conditions",
        "reason": "Runtime behavior; no JS execution in validator.",
    },
    {
        "check_id": "js.scope_hoisting_confusion",
        "reason": "Runtime behavior; no JS execution in validator.",
    },
    {
        "check_id": "js.this_binding_issues",
        "reason": "Runtime behavior; no JS execution in validator.",
    },
    {
        "check_id": "js.type_coercion_bugs",
        "reason": "Runtime behavior; no JS execution in validator.",
    },
    {
        "check_id": "js.module_bundler_mismatches",
        "reason": "Build/runtime integration scope, not static HTML validation.",
    },
]


def _record_check(rubric: dict, check_id: str, issues: list[str], note: str = "") -> None:
    rubric["checks"][check_id] = {
        "status": "fail" if issues else "pass",
        "issues": issues,
    }
    if note:
        rubric["checks"][check_id]["note"] = note


def _attr_text(value: Any) -> str:
    """Normalize BeautifulSoup attribute values into a stripped string."""
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(str(v) for v in value).strip()
    return str(value).strip()


def _has_ancestor_named(node: Tag, names: set[str]) -> bool:
    parent = node.parent
    while isinstance(parent, Tag):
        if parent.name in names:
            return True
        parent = parent.parent
    return False


def _has_descendant_named(node: Tag, names: set[str]) -> bool:
    for descendant in node.descendants:
        if isinstance(descendant, Tag) and descendant.name in names:
            return True
    return False


def evaluate_html_rubric(
    soup: BeautifulSoup, final_tag_mismatches: list[dict]
) -> tuple[dict, list[str]]:
    """
    Evaluate rubric checks that can be validated from static HTML.

    Returns:
      - rubric diagnostics payload
      - flattened list of rubric issues (strings)
    """
    rubric = {
        "reference": RUBRIC_REFERENCE,
        "checks": {},
        "skipped_checks": [dict(item) for item in _SKIPPED_CHECKS],
    }
    issues: list[str] = []

    mismatched_tag_issues = [
        f"<{mismatch['tag']}> open={mismatch['open']} close={mismatch['close']}"
        for mismatch in final_tag_mismatches
    ]
    _record_check(rubric, "html.unclosed_or_mismatched_tags", mismatched_tag_issues)
    issues.extend(
        [
            f"final_html has unbalanced <{mismatch['tag']}> tags: "
            f"open={mismatch['open']}, close={mismatch['close']}."
            for mismatch in final_tag_mismatches
        ]
    )

    invalid_nesting_issues: list[str] = []
    for p in soup.find_all("p"):
        if not isinstance(p, Tag):
            continue
        for child in p.find_all(True):
            if isinstance(child, Tag) and child.name in _BLOCK_TAGS:
                invalid_nesting_issues.append(f"Block <{child.name}> nested inside <p>.")
                break
    for li in soup.find_all("li"):
        if not isinstance(li, Tag):
            continue
        if not _has_ancestor_named(li, {"ul", "ol"}):
            invalid_nesting_issues.append("<li> found outside <ul>/<ol>.")
    _record_check(rubric, "html.invalid_nesting", invalid_nesting_issues)
    issues.extend(invalid_nesting_issues)

    required_attr_issues: list[str] = []
    for img in soup.find_all("img"):
        if not isinstance(img, Tag):
            continue
        alt = _attr_text(img.get("alt"))
        if not alt:
            required_attr_issues.append("<img> is missing non-empty alt attribute.")

    for label in soup.find_all("label"):
        if not isinstance(label, Tag):
            continue
        label_for = _attr_text(label.get("for"))
        has_nested_control = _has_descendant_named(label, {"input", "select", "textarea"})
        if not label_for and not has_nested_control:
            required_attr_issues.append("<label> is missing 'for' attribute and has no nested form control.")

    for control in soup.select("input, select, textarea"):
        if not isinstance(control, Tag):
            continue
        if control.name == "input":
            input_type = _attr_text(control.get("type") or "text").lower()
            if input_type in _NAMELESS_INPUT_TYPES_OK:
                continue
        name_attr = _attr_text(control.get("name"))
        if not name_attr:
            required_attr_issues.append(f"<{control.name}> is missing 'name' attribute.")
    _record_check(rubric, "html.missing_required_attributes", required_attr_issues)
    issues.extend(required_attr_issues)

    seen_ids: dict[str, int] = {}
    duplicate_id_issues: list[str] = []
    for node in soup.find_all(attrs={"id": True}):
        if not isinstance(node, Tag):
            continue
        node_id = _attr_text(node.get("id"))
        if not node_id:
            continue
        seen_ids[node_id] = seen_ids.get(node_id, 0) + 1
    for node_id, count in seen_ids.items():
        if count > 1:
            duplicate_id_issues.append(f"Duplicate id '{node_id}' appears {count} times.")
    _record_check(rubric, "html.duplicate_ids", duplicate_id_issues)
    issues.extend(duplicate_id_issues)

    broken_path_issues: list[str] = []
    for anchor in soup.find_all("a", href=True):
        if not isinstance(anchor, Tag):
            continue
        href = _attr_text(anchor.get("href"))
        if href == "":
            broken_path_issues.append("<a> has empty href.")
    for tag_name, attr in (("img", "src"), ("script", "src"), ("link", "href")):
        for node in soup.find_all(tag_name):
            if not isinstance(node, Tag):
                continue
            val = _attr_text(node.get(attr))
            if not val:
                broken_path_issues.append(f"<{tag_name}> has empty {attr}.")
    _record_check(
        rubric,
        "html.broken_links_paths",
        broken_path_issues,
        note="Static presence checks only; cannot verify external URL reachability here.",
    )
    issues.extend(broken_path_issues)

    script_order_issues: list[str] = []
    for script in soup.find_all("script"):
        if not isinstance(script, Tag):
            continue
        in_head = script.find_parent("head") is not None
        if in_head:
            has_defer = script.has_attr("defer")
            has_async = script.has_attr("async")
            is_module = _attr_text(script.get("type")).lower() == "module"
            if not (has_defer or has_async or is_module):
                script_order_issues.append(
                    "Script in <head> should declare defer/async or type='module'."
                )
    _record_check(rubric, "html.script_loading_order", script_order_issues)
    issues.extend(script_order_issues)

    meta_issues: list[str] = []
    charset_meta = soup.find("meta", attrs={"charset": True})
    if charset_meta is None:
        meta_issues.append("Missing <meta charset='utf-8'>.")
    viewport_meta = soup.find("meta", attrs={"name": _VIEWPORT_NAME_RE})
    if viewport_meta is None:
        meta_issues.append("Missing viewport meta tag.")
    _record_check(rubric, "html.encoding_and_viewport", meta_issues)
    issues.extend(meta_issues)

    return rubric, issues
