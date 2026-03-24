"""
Template Field Config Service — read/write field source & rules in schema.json.

Operates on template_storage/{doc_type}/schema.json.
Merges source + rules into existing schema properties (preserves type, default, items).
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

from shared.constants import TEMPLATE_STORAGE_DIR

VALID_SOURCES = {"user", "backend", "preview", "default", "frontend"}

# Allowed rule keys and their expected types
VALID_RULE_KEYS = {
    "auto_fill": str,       # e.g. "today", "quotation_number"
    "format": str,           # e.g. "YYYY-MM-DD"
    "prefix": str,           # e.g. "Q-"
    "sequence": str,         # e.g. "quotation_number"
    "fallback": str,         # fallback value
    "editable": bool,        # whether field is editable on preview
}

# Key name pattern: alphanumeric + underscores, no leading digits
_KEY_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _validate_key_name(key: str) -> Optional[str]:
    """Return an error message if the key name is invalid, else None."""
    if not isinstance(key, str) or not key:
        return f"Field key must be a non-empty string, got: {key!r}"
    if len(key) > 64:
        return f"Field key '{key}' exceeds max length of 64 characters"
    if not _KEY_PATTERN.match(key):
        return (
            f"Field key '{key}' contains invalid characters. "
            "Use only letters, digits, and underscores (must start with a letter or underscore)."
        )
    return None


def _validate_rules(rules: Any, field_key: str) -> Optional[str]:
    """Return an error message if rules are malformed, else None."""
    if rules is None:
        return None
    if not isinstance(rules, dict):
        return f"'rules' for field '{field_key}' must be a dict, got {type(rules).__name__}"
    unknown = set(rules.keys()) - set(VALID_RULE_KEYS.keys())
    if unknown:
        return (
            f"Unknown rule keys {sorted(unknown)} for field '{field_key}'. "
            f"Valid: {sorted(VALID_RULE_KEYS.keys())}"
        )
    for rk, expected_type in VALID_RULE_KEYS.items():
        if rk in rules and not isinstance(rules[rk], expected_type):
            return (
                f"Rule '{rk}' for field '{field_key}' must be {expected_type.__name__}, "
                f"got {type(rules[rk]).__name__}"
            )
    return None


def _schema_path(doc_type: str) -> Path:
    return TEMPLATE_STORAGE_DIR / doc_type / "schema.json"


def _load_schema(doc_type: str) -> Optional[Dict[str, Any]]:
    path = _schema_path(doc_type)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _save_schema(doc_type: str, schema: Dict[str, Any]) -> None:
    path = _schema_path(doc_type)
    path.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def get_field_config(doc_type: str) -> Tuple[Dict[str, Any], int]:
    schema = _load_schema(doc_type)
    if schema is None:
        return {"error": f"No schema.json found for doc_type '{doc_type}'"}, 404

    props = schema.get("properties", {})
    fields = {}
    for key, prop_def in props.items():
        fields[key] = {
            "type": prop_def.get("type", "string"),
            "source": prop_def.get("source", "user"),
            "rules": prop_def.get("rules"),
        }
        if prop_def.get("default") is not None:
            fields[key]["default"] = prop_def["default"]

    return {"doc_type": doc_type, "fields": fields}, 200


def update_field_config(
    doc_type: str, fields: Dict[str, Dict[str, Any]]
) -> Tuple[Dict[str, Any], int]:
    schema = _load_schema(doc_type)
    if schema is None:
        return {"error": f"No schema.json found for doc_type '{doc_type}'"}, 404

    props = schema.get("properties", {})

    # Collect unknown keys for a single error message
    unknown_keys: List[str] = []
    for key in fields:
        key_err = _validate_key_name(key)
        if key_err:
            return {"error": key_err}, 400
        if key not in props:
            unknown_keys.append(key)

    if unknown_keys:
        return {
            "error": f"Unknown field keys: {unknown_keys}. Valid keys: {sorted(props.keys())}"
        }, 400

    for key, config in fields.items():
        source = config.get("source")
        if source is not None:
            if source not in VALID_SOURCES:
                return {"error": f"Invalid source '{source}' for field '{key}'. Valid: {sorted(VALID_SOURCES)}"}, 400
            props[key]["source"] = source

        rules = config.get("rules")
        rules_err = _validate_rules(rules, key)
        if rules_err:
            return {"error": rules_err}, 400
        if rules is not None:
            props[key]["rules"] = rules

    _save_schema(doc_type, schema)
    logger.info("Updated field config for doc_type '%s': %s", doc_type, list(fields.keys()))

    return get_field_config(doc_type)
