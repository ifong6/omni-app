"""
Template Field Resolver — pure-data node (no LLM call).

Loads the template schema for the detected doc_type, groups fields
by source annotation, and writes the categorized dictionary into state.
Downstream nodes consume only the bucket they need (e.g. info_extractor
reads ``template_fields["user"]``).
"""

import logging

from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.state.intent_field_mapping import (
    INTENT_DOC_TYPE_MAP,
    FIELD_EXTRACTION_INSTRUCTIONS,
    get_required_fields_for_intents,
)
from finance_agent.services.template_schema_loader import (
    load_active_schema,
    load_learned_profile,
    build_field_dictionary,
    build_field_dictionary_from_learned,
)

logger = logging.getLogger(__name__)


def _drop_auto_captured(
    user_bucket: dict,
    doc_type: str | None,
    company_defaults: dict | None = None,
) -> dict:
    """
    Drop fields the template captures on its own so the clarifier never asks:

      - ``*_signature_date``      — signed later, stays a placeholder at creation
      - ``{doc_type}_date``       — set automatically at creation time
      - ``{doc_type}_number``     — generated from the numbering pattern
      - ``remarks``               — company boilerplate
      - ``customer_name``         — derived from the job (client field)
      - keys in company_defaults  — learned company identity (address/phone/email)

    ``customer_address`` / ``customer_phone`` are NOT dropped — they are marked
    ``optional`` so the clarifier asks for them once (skippable, non-blocking).

    Only applied to template-driven buckets; the hardcoded fallback fields
    (e.g. payment_date for receipts) are genuine user inputs and keep asking.
    """
    defaults = company_defaults or {}
    auto_keys = {f"{doc_type}_date", f"{doc_type}_number"} if doc_type else set()
    optional_keys = {"customer_address", "customer_phone"}

    kept = {}
    for key, prop_def in user_bucket.items():
        if (
            key.endswith("_signature_date")
            or key in auto_keys
            or key in ("remarks", "customer_name")
            or key in defaults
        ):
            logger.debug("Dropping auto-captured field '%s' from user bucket", key)
            continue
        if key in optional_keys:
            prop_def = {**prop_def, "optional": True}
        kept[key] = prop_def
    return kept


def _fallback_field_dictionary(intents: list[str]) -> dict:
    """
    Build a field dictionary from hardcoded INTENT_REQUIRED_FIELDS
    for intents that don't have a template schema (e.g. job:create).

    All fields are placed under the "user" bucket. ``customer_address`` /
    ``customer_phone`` are marked optional (asked once, never block) — mirrors
    the template-driven path in ``_drop_auto_captured``.
    """
    optional_keys = {"customer_address", "customer_phone"}
    fields = get_required_fields_for_intents(intents)
    user_bucket = {}
    for field in fields:
        prop_def = {
            "type": "string",
            "description": FIELD_EXTRACTION_INSTRUCTIONS.get(field, ""),
        }
        if field in optional_keys:
            prop_def["optional"] = True
        user_bucket[field] = prop_def
    return {"user": user_bucket}


def template_field_resolver_node(state: FinanceAgentState):
    logger.info("[template_field_resolver_node]")
    intents = state.get("intents") or []

    if not intents:
        logger.warning("template_field_resolver_node called with empty intents")
        return {"template_fields": {"user": {}}}

    # Try to find a template schema for any template-driven intent
    doc_type = None
    schema = None
    learned = None
    for intent in intents:
        dt = INTENT_DOC_TYPE_MAP.get(intent)
        if dt is not None:
            # Prefer learned profile (aggregated from multiple uploads)
            try:
                learned = load_learned_profile(dt)
            except Exception:
                learned = None
            try:
                schema = load_active_schema(dt)
            except Exception:
                logger.warning(
                    "Failed to load schema for doc_type '%s', falling back to hardcoded fields",
                    dt,
                    exc_info=True,
                )
                schema = None
            if schema is not None or learned is not None:
                doc_type = dt
                break

    if learned is not None:
        # Use learned profile — richer knowledge from multiple uploads
        field_dict = build_field_dictionary_from_learned(learned)
        field_dict["user"] = _drop_auto_captured(
            field_dict.get("user", {}), doc_type, learned.get("company_defaults")
        )
        field_dict["doc_type"] = doc_type
        field_dict["learned_profile"] = learned
        user_count = len(field_dict.get("user", {}))
        logger.info(
            "Loaded learned profile for '%s': %d fields (%s confidence, %d samples)",
            doc_type, user_count, learned.get("confidence", "?"), learned.get("sample_count", 0),
        )
    elif schema is not None:
        field_dict = build_field_dictionary(schema)
        if field_dict.get("user"):
            field_dict["user"] = _drop_auto_captured(field_dict["user"], doc_type)
        if not field_dict.get("user"):
            logger.warning(
                "Schema for doc_type '%s' has no 'user' source fields — downstream extraction may be empty",
                doc_type,
            )
        field_dict["doc_type"] = doc_type
        user_count = len(field_dict.get("user", {}))
        logger.info("Loaded field dictionary for '%s': %d user fields", doc_type, user_count)
    else:
        logger.warning(
            "No template schema found for intents %s — using hardcoded fallback fields",
            intents,
        )
        field_dict = _fallback_field_dictionary(intents)
        user_count = len(field_dict.get("user", {}))
        logger.info("Fallback field dictionary: %d user fields", user_count)

    logger.debug("Sources: %s", [k for k in field_dict if k != 'doc_type'])

    return {"template_fields": field_dict}
