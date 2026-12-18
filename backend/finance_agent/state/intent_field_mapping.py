from typing import List

# ============================================================================
# Loaded from backend/config/omni-staged.yaml (workflows + entities).
# Edit the YAML, not this file:
#   INTENT_DOC_TYPE_MAP           <- workflows[].doc_type
#   INTENT_REQUIRED_FIELDS        <- workflows[].needs
#   FIELD_EXTRACTION_INSTRUCTIONS <- entities[].description
#   FIELD_DISPLAY_NAMES           <- entities[].display
# ============================================================================

from util_services.prompt_registry import (
    doc_type_map,
    entity_display_names,
    entity_instructions,
    required_fields_map,
)

INTENT_DOC_TYPE_MAP = doc_type_map()
INTENT_REQUIRED_FIELDS = required_fields_map()
FIELD_EXTRACTION_INSTRUCTIONS = entity_instructions()
FIELD_DISPLAY_NAMES = entity_display_names()


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def get_required_fields_for_intents(intents: list[str]) -> list[str]:
    all_fields = set()
    for intent in intents:
        fields = INTENT_REQUIRED_FIELDS.get(intent, [])
        all_fields.update(fields)
    return list(all_fields)


def get_field_display_name(field_key: str) -> str:
    return FIELD_DISPLAY_NAMES.get(field_key, field_key)


def get_field_extraction_instruction(field_key: str) -> str:
    return FIELD_EXTRACTION_INSTRUCTIONS.get(field_key, field_key)


def validate_field_coverage() -> dict:
    all_referenced_fields = set()
    for fields in INTENT_REQUIRED_FIELDS.values():
        all_referenced_fields.update(fields)

    missing_instructions = [
        f for f in all_referenced_fields
        if f not in FIELD_EXTRACTION_INSTRUCTIONS
    ]

    missing_display_names = [
        f for f in all_referenced_fields
        if f not in FIELD_DISPLAY_NAMES
    ]

    return {
        "valid": len(missing_instructions) == 0 and len(missing_display_names) == 0,
        "missing_instructions": missing_instructions,
        "missing_display_names": missing_display_names,
    }


_validation_result = validate_field_coverage()
if not _validation_result["valid"]:
    import warnings
    warning_msg = "Intent field mapping configuration is incomplete:\n"
    if _validation_result["missing_instructions"]:
        warning_msg += f"  Missing extraction instructions: {_validation_result['missing_instructions']}\n"
    if _validation_result["missing_display_names"]:
        warning_msg += f"  Missing display names: {_validation_result['missing_display_names']}\n"
    warnings.warn(warning_msg, UserWarning)
