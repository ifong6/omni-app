from typing import Dict, Any
from ..tools.render import render_jsx
from ..tools.compute_diff import compute_diff_image
from ...config.settings import settings
from ..DocumentState import DocumentState


async def visual_validate(state: DocumentState) -> Dict[str, Any]:
    """
    Layer 3: Render JSX to PNG and compute pixelmatch diff with SSIM score.
    Separated from diagnosis to match E2E pipeline structure.
    """
    job_id = state["job_id"]
    merged_jsx: str = state.get("merged_jsx", "")
    screenshot_ref = state["screenshot_ref"]
    iteration = state.get("iteration", 0)

    if not merged_jsx:
        raise ValueError("merged_jsx is required for validation")

    # 1. Render React -> PNG
    rendered_ref = await render_jsx(merged_jsx, job_id, iteration)

    # 2. Compute Diff
    diff_output = settings.STORAGE_ROOT / job_id / f"diff_iter_{iteration}.png"
    diff_result = await compute_diff_image(
        screenshot_ref, rendered_ref, str(diff_output)
    )

    ssim_score = diff_result["ssimScore"]
    pixel_diff_pct = diff_result["diffRatio"] * 100

    return {
        "rendered_image_ref": rendered_ref,
        "diff_image_ref": diff_result["diff_image_ref"],
        "ssim_score": ssim_score,
        "pixel_diff_pct": pixel_diff_pct,
        "iteration": iteration + 1,
    }
