"""Which insight lens a report gets: the first `insights.select` rule that matches the card's spec.

Same `when` grammar as cards.select (a list = any of; null = not set). No LLM and no report-engine
import, so report_engine.compute can mark every card with its lens for the app.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from util_services.prompt_registry import insights_config


def _matches(when: Optional[Dict[str, Any]], spec: Dict[str, Any]) -> bool:
    for key, want in (when or {}).items():
        have = spec.get(key)
        if want is None:
            if have not in (None, "", False):
                return False
        elif isinstance(want, list):
            if have not in want:
                return False
        elif have != want:
            return False
    return True


def lens_for(spec: Dict[str, Any]) -> Optional[str]:
    cfg = insights_config() or {}
    if not cfg.get("enabled", False):
        return None
    for rule in cfg.get("select") or []:
        if rule.get("when") and not _matches(rule["when"], spec or {}):
            continue
        lens = rule.get("lens")
        return lens if lens and lens != "none" and lens in (cfg.get("lenses") or {}) else None
    return None
