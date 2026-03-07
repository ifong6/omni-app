"""
Tool: interpret_diff
Wraps the GeminiClient to interpret a pixelmatch diff overlay image.
Used by the refine node when Gemini needs to re-diagnose after a fix attempt.
"""
from typing import List, Dict, Any
from ...services.gemini.client import GeminiClient
from ...prompts.gemini_interpret import build_gemini_interpret_prompt
from ..models import GeminiDiagnosisOutput


async def interpret_diff(
    diff_image_ref: str,
    current_jsx: str,
    ssim_score: float,
    pixel_diff_pct: float,
) -> List[Dict[str, Any]]:
    """
    Gemini 3 analyzes the diff overlay and returns structured diagnoses.
    Input: ONLY the diff image + current JSX + numeric context.
    """
    gemini_client = GeminiClient()

    system_prompt = build_gemini_interpret_prompt()
    user_prompt = (
        f"{system_prompt}\n\n"
        f"## Current JSX:\n```jsx\n{current_jsx}\n```\n\n"
        f"## Metrics\n"
        f"- SSIM Score: {ssim_score:.6f}\n"
        f"- Pixel Diff: {pixel_diff_pct:.2f}%\n\n"
        f"Analyze the attached diff image and return your diagnosis."
    )

    diagnosis: GeminiDiagnosisOutput = await gemini_client.interpret_diff(
        diff_image_path=diff_image_ref,
        prompt=user_prompt,
    )

    return [issue.model_dump() for issue in diagnosis.issues]
