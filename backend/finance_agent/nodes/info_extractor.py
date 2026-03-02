from app.finance_agent.state.FinanceAgentState import FinanceAgentState
from app.finance_agent.state.intent_field_mapping import (
    get_required_fields_for_intents,
    get_field_extraction_instruction
)
from app.llm.invoke_openai_llm import invoke_openai_llm
from pydantic import BaseModel, create_model, Field
from typing import Any
from app.finance_agent.prompts.info_extraction_prompt_template import INFO_EXTRACTION_PROMPT, InfoExtractionOutput


def info_extractor_node(state: FinanceAgentState):
    print("[FINANCE FLOW_INVOKE][info_extractor_node]")
    print(f"  [DEBUG] Intents: {state.get('intents')}")

    # STEP 1: Determine required fields
    required_fields = get_required_fields_for_intents(state.get("intents") or [])
    print(f"  [DEBUG] Required fields: {required_fields}")

    # STEP 2: Extract from current input + conversation history
    newly_extracted = extract_info(
        user_input=state["user_input"],
        messages=state.get("messages"),
        required_fields=required_fields
    )
    print(f"  [DEBUG] Newly extracted: {newly_extracted}")

    # STEP 3: Merge with previous extraction
    accumulated_info = merge_extracted_info(state.get("extracted_info") or {}, newly_extracted or {})
    print(f"  [DEBUG] Accumulated info: {accumulated_info}")

    # STEP 4: Validate completeness
    missing_fields = validate_required_fields(accumulated_info or {}, required_fields)
    print(f"  [DEBUG] Missing fields: {missing_fields}")

    if missing_fields:
        print("  [DEBUG] Incomplete - routing back to clarifier node")
        return {
            "human_clarification_flag": True,
            "missing_fields": missing_fields,
            "extracted_info": accumulated_info,
        }

    print("  [DEBUG] Complete - proceeding to planner node")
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

def build_extraction_schema(required_fields: list[str]) -> type[BaseModel]:
    field_definitions: dict[str, Any] = {
        field_name: (str | None, Field(default=None))
        for field_name in required_fields
    }

    ExtractedInfo = create_model(
        'ExtractedInfo',
        **field_definitions
    )

    return ExtractedInfo


def extract_info(user_input: str, messages: list, required_fields: list[str]) -> dict:
    conversation_history = "\n".join(
        format_message(msg) for msg in (messages or [])
    ) if messages else "(No previous messages)"

    field_instructions = "\n".join(
        f"- {field}: {get_field_extraction_instruction(field)}"
        for field in required_fields
    )

    prompt = INFO_EXTRACTION_PROMPT.format(
        conversation_history=conversation_history,
        user_input=user_input,
        field_instructions=field_instructions
    )

    ExtractionSchema = build_extraction_schema(required_fields)
    result = invoke_openai_llm(prompt, ExtractionSchema)

    extracted = {k: v for k, v in result.dict().items() if v is not None}

    return extracted


def merge_extracted_info(existing: dict, new: dict) -> dict:
    merged = (existing or {}).copy()
    merged.update(new)
    return merged


def validate_required_fields(extracted: dict, required: list[str]) -> list[str]:
    missing = [f for f in required if not extracted.get(f)]
    return missing