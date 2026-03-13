"""
Template Schema Loader — reads schema.json from template_storage
to derive required fields for the finance agent's missing-field check.

Loads template_storage/{doc_type}/schema.json (preferred) or the first
*.schema.json file found.  Builds a categorized field dictionary grouped
by the ``"source"`` annotation on each property.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

from shared.constants import TEMPLATE_STORAGE_DIR, SKIP_PROPS


def load_active_schema(doc_type: str) -> Optional[Dict[str, Any]]:
    """
    Load the schema for the active template of a given doc_type.

    Lookup order:
      1. template_storage/{doc_type}/schema.json   (canonical name)
      2. first *.schema.json found                  (pipeline-generated)

    Returns None if no schema exists.
    """
    storage_dir = TEMPLATE_STORAGE_DIR / doc_type
    if not storage_dir.is_dir():
        logger.info("No template_storage dir for doc_type '%s'", doc_type)
        return None

    # Prefer exact "schema.json"
    exact = storage_dir / "schema.json"
    if exact.is_file():
        logger.info("Loading template schema: %s", exact.name)
        return json.loads(exact.read_text(encoding="utf-8"))

    # Fallback to *.schema.json glob
    schema_files = sorted(storage_dir.glob("*.schema.json"))
    if not schema_files:
        logger.info("No schema found in template_storage/%s/", doc_type)
        return None

    schema_path = schema_files[0]
    logger.info("Loading template schema: %s", schema_path.name)
    return json.loads(schema_path.read_text(encoding="utf-8"))


def build_field_dictionary(schema: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """
    Group schema properties by their ``"source"`` annotation.

    Returns a dict keyed by source (``user``, ``backend``, ``preview``,
    ``default``, ``frontend``).  Each value is a dict of field_key → prop_def.
    Fields without a ``"source"`` annotation default to ``"user"``.
    """
    buckets: Dict[str, Dict[str, Any]] = {}
    for key, prop_def in schema.get("properties", {}).items():
        source = prop_def.get("source", "user")
        buckets.setdefault(source, {})[key] = prop_def
    return buckets


def get_required_fields_from_schema(schema: Dict[str, Any]) -> List[str]:
    """
    Extract user-fillable property keys from a props_schema.

    Filters out frontend-only props (interactive, signature_map, etc.)
    and array-type props (items are handled separately by the template filler).
    """
    props = schema.get("properties", {})
    fields = []
    for key, prop_def in props.items():
        if key in SKIP_PROPS:
            continue
        # Keep array props (like items) — user needs to provide line items
        fields.append(key)
    return fields


def get_field_display_name_from_schema(field_key: str, schema: Optional[Dict[str, Any]] = None) -> str:
    """
    Derive a user-friendly display name from a schema field key.

    Uses the schema's description if available, otherwise converts
    snake_case to Title Case.
    """
    if schema:
        prop_def = schema.get("properties", {}).get(field_key, {})
        desc = prop_def.get("description")
        if desc:
            return desc

    # snake_case → Title Case
    return field_key.replace("_", " ").title()


def get_field_extraction_instruction_from_schema(
    field_key: str, schema: Optional[Dict[str, Any]] = None
) -> str:
    """
    Build an LLM extraction instruction for a schema field.

    Uses schema metadata (type, description, default) to guide extraction.
    """
    if not schema:
        return f"Extract the value for '{field_key}'"

    prop_def = schema.get("properties", {}).get(field_key, {})
    prop_type = prop_def.get("type", "string")
    desc = prop_def.get("description", "")
    default = prop_def.get("default", "")

    parts = []
    if desc:
        parts.append(desc)

    if prop_type == "array":
        item_props = prop_def.get("items", {}).get("properties", {})
        if item_props:
            sub_fields = ", ".join(item_props.keys())
            parts.append(f"List of items, each with: {sub_fields}")
    elif prop_type == "number":
        parts.append("Numeric value")
    elif prop_type == "string" and default and default.startswith("{{"):
        # Placeholder default — just use field name as hint
        pass

    if not parts:
        return f"Extract the value for '{field_key.replace('_', ' ')}'"

    return ". ".join(parts)
