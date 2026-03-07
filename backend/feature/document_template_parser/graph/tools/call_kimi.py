"""
Tool: call_kimi
Re-prompts Kimi K2.5 with a specific region that needs layout correction.
Used by the refine node when Gemini diagnoses blame = "kimi_layout".
"""
from typing import Dict, Any
from ...services.kimi.client import KimiClient


async def call_kimi(
    reference_image_path: str,
    problem_region: Dict[str, Any],
    current_jsx: str,
) -> str:
    """
    Re-prompt Kimi to fix a specific layout region.
    Returns corrected JSX string for the problem region.
    """
    kimi_client = KimiClient()

    prompt = f"""
You are fixing a specific region of a React component layout.

## Problem Region
- Location: {problem_region.get("location", "unknown")}
- Category: {problem_region.get("category", "unknown")}
- Description: {problem_region.get("description", "")}
- Suggested Fix: {problem_region.get("suggested_fix", "")}

## Current JSX (full component):
```jsx
{current_jsx}
```

## Instructions
1. Look at the reference screenshot (attached) for the correct layout.
2. Focus on the problem region described above.
3. Return ONLY the corrected portion of the JSX that fixes this specific issue.
4. Return your answer as JSON: {{"imports": [], "jsx": "<corrected full component>", "explanation": "what you changed", "metadata": {{"text_blocks": []}}}}
"""

    response = await kimi_client.generate_layout(reference_image_path, prompt)
    return response.jsx
