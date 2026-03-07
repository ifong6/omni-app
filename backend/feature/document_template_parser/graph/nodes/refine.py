from typing import Dict, Any, List

try:
    from backend.util_services.llm_wrapper import invoke_llm
except ImportError:
    from util_services.llm_wrapper import invoke_llm

from ..DocumentState import DocumentState
from ..models import ClaudeRefineOutput
from ...prompts.claude_refine import build_claude_refine_prompt
from ...config.settings import settings


async def react_refine(state: DocumentState) -> Dict[str, Any]:
    """
    Refine: Claude reads Gemini diagnosis and applies targeted fixes.
    """
    current_jsx = state["merged_jsx"]
    diagnosis = state.get("gemini_diagnosis", [])
    layout_metadata = state.get("layout_metadata", {})

    # Build prompt
    prompt = build_claude_refine_prompt(current_jsx, diagnosis, layout_metadata)

    # Call Claude via invoke_llm with Pydantic model enforcement
    response: ClaudeRefineOutput = invoke_llm(
        prompt=prompt,
        response_model=ClaudeRefineOutput,
        llm_model=settings.CLAUDE_MODEL,
    )

    return {
        "merged_jsx": response.refined_jsx,
        "metadata": {
            **state.get("metadata", {}),
            "refine_fixes": response.fixed_issues,
        },
        "layout_metadata": layout_metadata,
    }
