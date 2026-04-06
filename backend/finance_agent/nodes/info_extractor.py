import logging

from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.state.intent_field_mapping import (
    get_required_fields_for_intents,
    get_field_extraction_instruction,
)
from util_services.llm_wrapper import invoke_llm
from pydantic import BaseModel, create_model, Field
from typing import Any
from finance_agent.prompts.info_extraction_prompt_template import INFO_EXTRACTION_PROMPT, InfoExtractionOutput

logger = logging.getLogger(__name__)


def info_extractor_node(state: FinanceAgentState):
    logger.info("[info_extractor_node] Intents: %s", state.get("intents"))

    # STEP 1: Read required fields from template_fields (set by resolver node)
    template_fields = state.get("template_fields")

    if template_fields and "user" in template_fields:
        user_fields = template_fields["user"]
        required_fields = list(user_fields.keys())
        logger.info("  [SCHEMA] Using %d user fields from template_fields", len(required_fields))
    else:
        # Fallback: resolver didn't run or produced no result
        intents = state.get("intents") or []
        required_fields = get_required_fields_for_intents(intents)
        user_fields = None
        logger.info("  [FALLBACK] Using %d hardcoded fields", len(required_fields))

    logger.debug("Required fields: %s", required_fields)

    # STEP 2: Extract from current input + conversation history
    newly_extracted = extract_info(
        user_input=state.get("user_input"),
        messages=state.get("messages"),
        required_fields=required_fields,
        user_fields=user_fields,
    )
    logger.debug("Newly extracted: %s", newly_extracted)

    # STEP 3: Merge with previous extraction
    accumulated_info = merge_extracted_info(state.get("extracted_info") or {}, newly_extracted or {})
    logger.debug("Accumulated info: %s", accumulated_info)

    # STEP 4: Validate completeness
    missing_fields = validate_required_fields(accumulated_info or {}, required_fields)
    logger.debug("Missing fields: %s", missing_fields)

    if missing_fields:
        logger.debug("Incomplete - routing back to clarifier node")
        return {
            "human_clarification_flag": True,
            "missing_fields": missing_fields,
            "extracted_info": accumulated_info,
        }

    logger.debug("Complete - proceeding to planner node")
    return {
        "human_clarification_flag": False,
        "missing_fields": None,
        "extracted_info": accumulated_info,
    }


# ------------------------------------------------------------ #
#                      Helper Functions                        #
# ------------------------------------------------------------ #

def format_message(msg) -> str:
    if isinstance(msg, dict):
        role = msg.get('type', 'unknown')
        content = msg.get('content', '')
    else:
        role = msg.type if hasattr(msg, 'type') else 'unknown'
        content = msg.content if hasattr(msg, 'content') else ''
    return f"{role}: {content}"

def build_extraction_schema(
    required_fields: list[str],
    user_fields: dict | None = None,
) -> type[BaseModel]:
    field_definitions: dict[str, Any] = {}
    for field_name in required_fields:
        field_type = str | None
        if user_fields and field_name in user_fields:
            prop_type = user_fields[field_name].get("type")
            if prop_type == "array":
                field_type = list | None
            elif prop_type == "number":
                field_type = float | None
        field_definitions[field_name] = (field_type, Field(default=None))

    ExtractedInfo = create_model(
        'ExtractedInfo',
        **field_definitions
    )

    return ExtractedInfo


def _build_field_instructions(required_fields: list[str], user_fields: dict | None) -> str:
    """
    Build LLM extraction instructions from the template field dictionary.

    When user_fields is available (schema-driven), uses field type/description
    as structured context. Falls back to hardcoded FIELD_EXTRACTION_INSTRUCTIONS.
    """
    lines = []
    for field in required_fields:
        if user_fields and field in user_fields:
            prop_def = user_fields[field]
            prop_type = prop_def.get("type", "string")
            desc = prop_def.get("description", "")

            if prop_type == "array":
                item_props = prop_def.get("items", {}).get("properties", {})
                sub_fields = ", ".join(item_props.keys()) if item_props else ""
                instruction = f"List of items, each with: {sub_fields}" if sub_fields else "List of items"
            elif prop_type == "number":
                instruction = desc or "Numeric value"
            else:
                instruction = desc or f"Extract the value for '{field.replace('_', ' ')}'"

            lines.append(f"- {field} ({prop_type}): {instruction}")
        else:
            lines.append(f"- {field}: {get_field_extraction_instruction(field)}")

    return "\n".join(lines)


def extract_info(user_input: str, messages: list, required_fields: list[str], user_fields: dict | None = None) -> dict:
    conversation_history = "\n".join(
        format_message(msg) for msg in (messages or [])
    ) if messages else "(No previous messages)"

    field_instructions = _build_field_instructions(required_fields, user_fields)

    prompt = INFO_EXTRACTION_PROMPT.format(
        conversation_history=conversation_history,
        user_input=user_input,
        field_instructions=field_instructions
    )

    ExtractionSchema = build_extraction_schema(required_fields, user_fields)
    result = invoke_llm(prompt, ExtractionSchema)

    extracted = {k: v for k, v in result.model_dump().items() if v is not None}

    return extracted


def merge_extracted_info(existing: dict, new: dict) -> dict:
    merged = (existing or {}).copy()
    merged.update(new)
    return merged


def validate_required_fields(extracted: dict, required: list[str]) -> list[str]:
    missing = [f for f in required if extracted.get(f) is None]
    return missing
