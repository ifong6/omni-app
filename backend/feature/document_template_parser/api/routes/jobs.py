"""
Job monitoring and result retrieval endpoints.
GET /templates/jobs/{job_id}           — poll status
GET /templates/jobs/{job_id}/result    — get final JSX + publish info
GET /templates/jobs/{job_id}/artifacts/{type} — serve images (reference, render, diff)
POST /templates/jobs/{job_id}/layout-adjustments — save layout adjustments
GET /templates/jobs/{job_id}/layout-classification — get classification data
"""
import json
from pathlib import Path
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse

from ..schemas.responses import JobStatusResponse, JobResultResponse, PublishInfo
from ...services.job_manager import job_manager, JobStatus
from ...config.settings import settings

router = APIRouter(prefix="/templates/jobs", tags=["Template Jobs"])


@router.get("/{job_id}", response_model=JobStatusResponse)
async def get_job_status(job_id: str):
    """Poll the current status of a conversion job."""
    record = job_manager.get_job(job_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    return JobStatusResponse(
        job_id=record.job_id,
        status=record.status.value,
        current_step=record.current_step,
        iteration=record.iteration,
        pixel_match_score=record.pixel_match_score,
        pixel_diff_pct=record.pixel_diff_pct,
        error=record.error,
        layout_editor_ready=(record.status == JobStatus.AWAITING_LAYOUT),
    )


@router.get("/{job_id}/result", response_model=JobResultResponse)
async def get_job_result(job_id: str):
    """Retrieve the final JSX output and publish info for a completed job."""
    record = job_manager.get_job(job_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    if record.status.value not in ("completed", "failed"):
        raise HTTPException(
            status_code=202,
            detail=f"Job {job_id} is still {record.status.value}. Poll /templates/jobs/{job_id} for status.",
        )

    publish_info = None
    if record.publish_info:
        publish_info = PublishInfo(**record.publish_info)

    return JobResultResponse(
        job_id=record.job_id,
        status=record.status.value,
        jsx=record.result_jsx,
        pixel_match_score=record.pixel_match_score,
        iterations=record.iteration,
        publish_info=publish_info,
        error=record.error,
    )


@router.get("/{job_id}/artifacts/{artifact_type}")
async def get_job_artifact(job_id: str, artifact_type: str):
    """
    Serve visual artifacts for debugging/UI preview.

    artifact_type:
      - reference: original PDF screenshot (300 DPI)
      - render: latest Puppeteer render of merged JSX
      - diff: pixelmatch diff overlay (red = differences)
    """
    record = job_manager.get_job(job_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    job_dir = settings.STORAGE_ROOT / job_id

    artifact_map = {
        "reference": job_dir / "reference.png",
        "render": _find_latest(job_dir, "render_iter_"),
        "diff": _find_latest(job_dir, "diff_iter_"),
    }

    if artifact_type not in artifact_map:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown artifact_type '{artifact_type}'. Use: reference, render, diff",
        )

    file_path = artifact_map[artifact_type]

    if file_path is None or not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Artifact '{artifact_type}' not found for job {job_id}",
        )

    return FileResponse(
        path=str(file_path),
        media_type="image/png",
        filename=f"{job_id}_{artifact_type}.png",
    )


@router.post("/{job_id}/layout-adjustments")
async def save_layout_adjustments(job_id: str, adjustments: dict = Body(...)):
    """
    Save user-confirmed signature layout adjustments from the Step 7.9 editor.
    Called by the frontend when the user clicks "Confirm Layout".
    """
    record = job_manager.get_job(job_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    # Write adjustments to the layout editor directory
    editor_dir = settings.STORAGE_ROOT / job_id / "7_9_layout_editor"
    editor_dir.mkdir(parents=True, exist_ok=True)
    adjustments_path = editor_dir / "adjustments.json"
    adjustments_path.write_text(
        json.dumps(adjustments, ensure_ascii=False, indent=2)
    )

    return {"status": "saved", "adjustments_count": len(adjustments)}


@router.get("/{job_id}/layout-classification")
async def get_layout_classification(job_id: str):
    """
    Get the signature classification data for the Step 7.9 editor.
    The frontend uses this to build the draggable element list.
    """
    record = job_manager.get_job(job_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    classification_path = settings.STORAGE_ROOT / job_id / "7_9_layout_editor" / "classification.json"
    if not classification_path.exists():
        raise HTTPException(status_code=404, detail="Classification not available yet")

    return json.loads(classification_path.read_text(encoding="utf-8"))


def _find_latest(job_dir: Path, prefix: str) -> Path | None:
    """Find the latest iteration file matching prefix (e.g. render_iter_2.png)."""
    candidates = sorted(job_dir.glob(f"{prefix}*.png"), reverse=True)
    return candidates[0] if candidates else None
