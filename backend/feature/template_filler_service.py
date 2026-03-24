"""
Template Filler Service — deterministic mapper between finance agent output and template props.

Reads the props_schema.json produced by the template pipeline, matches incoming data keys
to schema properties (exact match), type-coerces, and returns filled props
ready to be rendered by the frontend JsxPreview component.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, Optional, Set

logger = logging.getLogger(__name__)

from shared.constants import TEMPLATE_STORAGE_DIR, SKIP_PROPS


# ── File loaders ────────────────────────────────────────────────────

def _load_jsx(template_id: str, doc_type: str) -> Optional[str]:
    path = TEMPLATE_STORAGE_DIR / doc_type / f"{template_id}.jsx"
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")


def _load_schema(template_id: str, doc_type: str) -> Optional[Dict[str, Any]]:
    path = TEMPLATE_STORAGE_DIR / doc_type / f"{template_id}.schema.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _scan_jsx_props(jsx_code: str) -> Set[str]:
    """Fallback: scan JSX source for props.xxx references."""
    return set(re.findall(r"props\.(\w+)", jsx_code))


# ── Core mapping logic ──────────────────────────────────────────────

def _coerce_type(value: Any, schema_type: Optional[str]) -> Any:
    """Type-coerce value to match schema expectation."""
    if schema_type == "number" and isinstance(value, str):
        try:
            return float(value)
        except (ValueError, TypeError):
            return value
    return value


def _coerce_items(items: list, numeric_keys: Set[str] | None = None) -> list:
    """Coerce numeric strings in list-of-dict items.

    *numeric_keys* is derived from the schema's ``items.properties`` —
    only fields whose schema type is ``"number"`` are coerced.
    """
    if not numeric_keys:
        return [row for row in items if isinstance(row, dict)]
    coerced = []
    for item in items:
        if not isinstance(item, dict):
            continue
        row = {}
        for k, v in item.items():
            if k in numeric_keys and isinstance(v, str):
                try:
                    v = float(v)
                except (ValueError, TypeError):
                    pass
            row[k] = v
        coerced.append(row)
    return coerced


def _fill_from_schema(
    schema: Dict[str, Any],
    data: Dict[str, Any],
) -> Dict[str, Any]:
    """Walk schema properties and fill from data via exact key match."""
    props = schema.get("properties", {})
    filled = {}

    for prop_key, prop_def in props.items():
        if prop_key in SKIP_PROPS:
            continue

        prop_type = prop_def.get("type")

        if prop_type == "array":
            if prop_key in data and isinstance(data[prop_key], list):
                item_props = prop_def.get("items", {}).get("properties", {})
                numeric_keys = {k for k, v in item_props.items() if v.get("type") == "number"}
                filled[prop_key] = _coerce_items(data[prop_key], numeric_keys)
            else:
                filled[prop_key] = prop_def.get("default", [])
            continue

        if prop_key in data and data[prop_key] is not None:
            filled[prop_key] = _coerce_type(data[prop_key], prop_type)
        else:
            filled[prop_key] = prop_def.get("default", "")

    filled["interactive"] = False
    return filled


def _fill_from_jsx_scan(
    jsx_props: Set[str],
    data: Dict[str, Any],
) -> Dict[str, Any]:
    """Fallback fill when no schema exists — use scanned prop names."""
    filled = {}

    for prop_key in jsx_props:
        if prop_key in SKIP_PROPS:
            continue

        if prop_key in data and data[prop_key] is not None:
            value = data[prop_key]
            if isinstance(value, list):
                filled[prop_key] = _coerce_items(value)  # no schema — skip coercion
            else:
                filled[prop_key] = value

    filled["interactive"] = False
    return filled


# ── Public API ──────────────────────────────────────────────────────

def fill_template(
    template_id: str,
    doc_type: str,
    data: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Fill a template's props with data from the finance agent.

    Returns:
        {
            "filled_props": { ... },
            "jsx_code": "...",
            "schema_used": bool,
        }

    On error returns:
        {
            "error": "...",
            "jsx_code": "..." or None,
        }
    """
    jsx_code = _load_jsx(template_id, doc_type)
    if jsx_code is None:
        return {"error": f"Template not found: {template_id}", "jsx_code": None}

    schema = _load_schema(template_id, doc_type)

    if schema is not None:
        logger.info("Filling template '%s' using props_schema.json", template_id)
        filled = _fill_from_schema(schema, data)
        return {"filled_props": filled, "jsx_code": jsx_code, "schema_used": True}

    logger.info("No schema found for '%s', falling back to JSX prop scanning", template_id)
    jsx_props = _scan_jsx_props(jsx_code)
    filled = _fill_from_jsx_scan(jsx_props, data)
    return {"filled_props": filled, "jsx_code": jsx_code, "schema_used": False}
