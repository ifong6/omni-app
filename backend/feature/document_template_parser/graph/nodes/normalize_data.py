from typing import Dict, Any
from pathlib import Path
import json

try:
    from backend.util_services.llm_wrapper import invoke_llm
except ImportError:
    from util_services.llm_wrapper import invoke_llm

from ..DocumentState import DocumentState
from ..models import ClaudeNormalizeOutput
from ...prompts.claude_normalize import build_claude_normalize_prompt
from ...config.settings import settings


async def normalize_data(state: DocumentState) -> Dict[str, Any]:
    """
    Step 5: Normalize parsed data — OCR correction, entity normalization,
    and semantic field mapping via Claude LLM.
    """
    parsed_data = state["parsed_data"]
    job_id = state["job_id"]

    # Build prompt
    prompt = build_claude_normalize_prompt(parsed_data)

    # Call Claude with structured output
    response: ClaudeNormalizeOutput = invoke_llm(
        prompt=prompt,
        response_model=ClaudeNormalizeOutput,
        llm_model=settings.CLAUDE_MODEL,
    )

    normalized = response.model_dump()

    # Persist normalized data to disk for inspection
    job_dir = settings.STORAGE_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "normalized_data.json").write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        f"[NORMALIZE] Saved normalized_data.json "
        f"({len(normalized.get('line_items', []))} line items, "
        f"{len(normalized.get('corrections_applied', []))} corrections)"
    )

    return {
        "normalized_data": normalized,
        "metadata": {
            **state.get("metadata", {}),
            "normalize_corrections": response.corrections_applied,
            "normalize_document_type": response.document_type,
        },
    }
