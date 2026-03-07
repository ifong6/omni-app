from typing import Dict, Any
from ...services.gemini.client import GeminiClient
from ...config.settings import settings
from ...prompts.gemini_interpret import build_gemini_interpret_prompt
from ..models import GeminiDiagnosisOutput
from ..DocumentState import DocumentState


async def gemini_diagnose(state: DocumentState) -> Dict[str, Any]:
    """
    Layer 3.5: Gemini diagnosis of visual diff issues.
    Only runs when SSIM is below threshold (conditional edge in workflow).
    """
    diff_image_ref = state.get("diff_image_ref", "")
    ssim_score = state.get("ssim_score", 0.0)
    pixel_diff_pct = state.get("pixel_diff_pct", 0.0)

    if not diff_image_ref:
        raise ValueError("diff_image_ref is required for diagnosis")

    # Initialize Gemini client
    gemini_client = GeminiClient()

    # Build structured prompt from centralized prompts
    system_prompt = build_gemini_interpret_prompt()
    user_context = (
        f"{system_prompt}\n\n"
        f"## Current Context\n"
        f"- SSIM Score: {ssim_score:.6f}\n"
        f"- Pixel Diff: {pixel_diff_pct:.2f}%\n\n"
        f"Analyze the attached diff image and return your diagnosis."
    )

    # Run Gemini diagnosis
    diagnosis: GeminiDiagnosisOutput = await gemini_client.interpret_diff(
        diff_image_path=diff_image_ref,
        prompt=user_context,
    )

    return {
        "gemini_diagnosis": [issue.model_dump() for issue in diagnosis.issues],
    }
