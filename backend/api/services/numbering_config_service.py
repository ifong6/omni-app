"""
Numbering Config Service — read/update numbering rules for a template.

Operates on the ``numbering_rules`` DB table via
``SupabaseNumberingRuleRepository``.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Tuple

from feature.numbering.models import NumberingRule, NumberSegment
from feature.numbering.repository import SupabaseNumberingRuleRepository

logger = logging.getLogger(__name__)


def get_numbering_config(template_id: str) -> Tuple[Dict[str, Any], int]:
    """Return all numbering rules for a template, keyed by field_key."""
    repo = SupabaseNumberingRuleRepository()
    rows = repo.get_rules_by_template(template_id)

    if not rows:
        return {"rules": {}, "template_id": template_id}, 200

    rules: Dict[str, Any] = {}
    for row in rows:
        rules[row["field_key"]] = {
            "id": str(row["id"]),
            "doc_number_type": row["doc_number_type"],
            "status": row["status"],
            "segments": row["segments"],
            "example_value": row["example_value"],
            "format_pattern": row.get("format_pattern"),
            "enable_revision": row["enable_revision"],
        }

    return {"rules": rules, "template_id": template_id}, 200


def update_numbering_config(
    template_id: str,
    field_key: str,
    updates: Dict[str, Any],
) -> Tuple[Dict[str, Any], int]:
    """
    Update a specific numbering rule.

    Accepted keys in *updates*:
        - ``status``: "confirmed" | "disabled" | "pending_review"
        - ``enable_revision``: bool
        - ``segments``: list of segment dicts (validated via Pydantic)
    """
    repo = SupabaseNumberingRuleRepository()
    rows = repo.get_rules_by_template(template_id)

    # Find the matching rule
    target = None
    for row in rows:
        if row["field_key"] == field_key:
            target = row
            break

    if target is None:
        return {
            "error": f"No numbering rule found for template={template_id} field={field_key}"
        }, 404

    # Build the DB update dict
    db_updates: Dict[str, Any] = {}

    # Status
    new_status = updates.get("status")
    if new_status is not None:
        valid_statuses = {"pending_review", "confirmed", "disabled"}
        if new_status not in valid_statuses:
            return {"error": f"Invalid status '{new_status}'. Valid: {sorted(valid_statuses)}"}, 400
        db_updates["status"] = new_status

    # Enable revision toggle
    enable_revision = updates.get("enable_revision")
    if enable_revision is not None:
        if not isinstance(enable_revision, bool):
            return {"error": "'enable_revision' must be a boolean"}, 400
        db_updates["enable_revision"] = enable_revision

    # Segments override
    new_segments = updates.get("segments")
    if new_segments is not None:
        try:
            validated = [NumberSegment.model_validate(s) for s in new_segments]
            db_updates["segments"] = [s.model_dump() for s in validated]
            # Recompute format_pattern
            rule = NumberingRule(
                segments=validated,
                example_value=target["example_value"],
                doc_number_type=target["doc_number_type"],
            )
            db_updates["format_pattern"] = rule.to_format_string()
        except Exception as e:
            return {"error": f"Invalid segments: {e}"}, 400

    if not db_updates:
        return {"error": "No valid update fields provided"}, 400

    repo.update_rule(str(target["id"]), db_updates)
    logger.info(
        "Updated numbering rule for template=%s field=%s: %s",
        template_id,
        field_key,
        list(db_updates.keys()),
    )

    # Return the refreshed config
    return get_numbering_config(template_id)
