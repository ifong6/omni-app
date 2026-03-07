from typing import Dict, Any, List

try:
    from backend.util_services.llm_wrapper import invoke_llm
except ImportError:
    from util_services.llm_wrapper import invoke_llm

from ..DocumentState import DocumentState
from ..models import ClaudeMergeOutput
from ...prompts.claude_merge import build_claude_merge_prompt
from ..tools.lookup_component import list_components
from ...config.settings import settings


async def react_merge(state: DocumentState) -> Dict[str, Any]:
    """
    Layer 2: Claude merges structured data into the React layout scaffold.
    Uses normalized_data (from Step 5) if available, otherwise falls back to raw parsed_data.
    """
    normalized_data = state.get("normalized_data", {})
    parsed_data = normalized_data if normalized_data else state["parsed_data"]
    layout_scaffold = state["layout_scaffold"]
    layout_metadata = state.get("layout_metadata", {})

    # Get available components (shadcn/ui)
    available_components = list_components()

    # Build prompt
    prompt = build_claude_merge_prompt(
        parsed_data,
        available_components,
        layout_metadata,
    )

    # Append the layout scaffold to the prompt context
    full_prompt = f"{prompt}\n\n## Layout Scaffold (Kimi):\n```jsx\n{layout_scaffold}\n```"

    # Call Claude via invoke_llm with Pydantic model enforcement
    response: ClaudeMergeOutput = invoke_llm(
        prompt=full_prompt,
        response_model=ClaudeMergeOutput,
        llm_model=settings.CLAUDE_MODEL,
    )

    return {
        "merged_jsx": response.merged_jsx,
        "metadata": {
            **state.get("metadata", {}),
            "merge_confidence": response.confidence,
            "merge_issues": response.issues,
        },
        "layout_metadata": layout_metadata,
    }
