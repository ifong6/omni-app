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


def _fallback_field_dictionary(intents: list[str]) -> dict:
    """
    Build a field dictionary from hardcoded INTENT_REQUIRED_FIELDS
    for intents that don't have a template schema (e.g. job:create).

    All fields are placed under the "user" bucket.
    """
    fields = get_required_fields_for_intents(intents)
    user_bucket = {}
    for field in fields:
        user_bucket[field] = {
            "type": "string",
            "description": FIELD_EXTRACTION_INSTRUCTIONS.get(field, ""),
        }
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
        field_dict["doc_type"] = doc_type
        field_dict["learned_profile"] = learned
        user_count = len(field_dict.get("user", {}))
        logger.info(
            "Loaded learned profile for '%s': %d fields (%s confidence, %d samples)",
            doc_type, user_count, learned.get("confidence", "?"), learned.get("sample_count", 0),
        )
    elif schema is not None:
        field_dict = build_field_dictionary(schema)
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
