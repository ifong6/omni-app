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

from shared.constants import TEMPLATE_STORAGE_DIR, SKIP_PROPS, LEARNED_PROFILE_FILENAME


def load_active_schema(doc_type: str) -> Optional[Dict[str, Any]]:
    """
    Load the schema for the active template of a given doc_type.

    Lookup strategy (unified with V3TemplateService):
      1. Look for schemas with "x-active": true flag
      2. If none marked active, prefer "schema.json" (canonical)
      3. Fallback to first *_schema.json found (underscore pattern)

    Returns None if no schema exists.
    """
    storage_dir = TEMPLATE_STORAGE_DIR / doc_type
    if not storage_dir.is_dir():
        logger.info("No template_storage dir for doc_type '%s'", doc_type)
        return None

    # Collect all schema files with underscore pattern (*_schema.json)
    schema_files = sorted(storage_dir.glob("*_schema.json"))

    # Also check for canonical schema.json
    canonical = storage_dir / "schema.json"
    if canonical.is_file() and canonical not in schema_files:
        schema_files.insert(0, canonical)

    if not schema_files:
        logger.info("No schema found in template_storage/%s/", doc_type)
        return None

    # Parse all schemas and find active one
    schemas = []
    for schema_path in schema_files:
        try:
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            is_active = schema.get("x-active", False)
            schemas.append({
                "path": schema_path,
                "schema": schema,
                "is_active": is_active
            })
        except json.JSONDecodeError as e:
            logger.warning(f"Corrupted schema file {schema_path}: {e}")
            continue

    if not schemas:
        logger.warning(f"All schema files in {storage_dir} are corrupted")
        return None

    # Prioritize schemas marked as active
    active_schemas = [s for s in schemas if s["is_active"]]

    if active_schemas:
        schema_info = active_schemas[0]
        logger.info("Loading active template schema: %s", schema_info["path"].name)
        return schema_info["schema"]
    else:
        # Fallback to first schema (preferring schema.json if it exists)
        schema_info = schemas[0]
        logger.info("Loading template schema (no active flag): %s", schema_info["path"].name)
        return schema_info["schema"]


def load_learned_profile(doc_type: str) -> Optional[Dict[str, Any]]:
    """
    Load the learned profile (_learned.json) for a doc_type.

    The learned profile aggregates knowledge from all uploaded templates:
    required/optional fields, company defaults, numbering patterns, etc.

    Returns None if no learned profile exists (falls back to single schema).
    """
    learned_path = TEMPLATE_STORAGE_DIR / doc_type / LEARNED_PROFILE_FILENAME
    if not learned_path.is_file():
        return None

    try:
        profile = json.loads(learned_path.read_text(encoding="utf-8"))
        logger.info(
            "Loaded learned profile for '%s': %d samples, confidence=%s",
            doc_type,
            profile.get("sample_count", 0),
            profile.get("confidence", "unknown"),
        )
        return profile
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("Failed to load learned profile %s: %s", learned_path, e)
        return None


def build_field_dictionary_from_learned(profile: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """
    Build a field dictionary from a learned profile.

    Maps learned profile fields into the same bucket format as
    build_field_dictionary() so downstream nodes work unchanged:
      - required + optional fields → "user" bucket
      - company_defaults → "default" bucket
    """
    buckets: Dict[str, Dict[str, Any]] = {"user": {}, "default": {}}

    fields = profile.get("fields", {})

    # Required fields → user bucket
    for key, field_info in fields.get("required", {}).items():
        if key in SKIP_PROPS:
            continue
        buckets["user"][key] = {
            "type": field_info.get("type", "string"),
            "learned_presence": field_info.get("seen_in", ""),
        }

    # Optional fields → user bucket (agent extracts if mentioned)
    for key, field_info in fields.get("optional", {}).items():
        if key in SKIP_PROPS:
            continue
        buckets["user"][key] = {
            "type": field_info.get("type", "string"),
            "learned_presence": field_info.get("seen_in", ""),
            "optional": True,
        }

    # Company defaults → default bucket
    for key, default_info in profile.get("company_defaults", {}).items():
        buckets["default"][key] = {
            "type": "string",
            "default": default_info.get("value", ""),
            "source": "constant",
            "confidence": default_info.get("confidence", ""),
        }

    return buckets


def build_field_dictionary(schema: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """
    Group schema properties by their ``"source"`` annotation.

    Returns a dict keyed by source.  Each value is a dict of field_key → prop_def.

    Source taxonomy:
      - ``"extract"``    — agent fills from user chat / uploaded document
      - ``"constant"``   — company identity, never changes (hidden from form)
      - ``"pattern"``    — numbering format with {tokens}, resolved at creation
      - ``"boilerplate"``— company standard text, pre-filled but editable
      - ``"backend"``    — auto-generated by server (dates, IDs)
      - ``"frontend"``   — UI-only control, not document data

    Fields without a ``"source"`` annotation default to ``"extract"``.
    Legacy ``"default"`` and ``"user"`` values are accepted for backwards compat.
    """
    buckets: Dict[str, Dict[str, Any]] = {}
    for key, prop_def in schema.get("properties", {}).items():
        source = prop_def.get("source", "extract")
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
