"""
Template conversion endpoints.
POST /templates/convert/upload   — direct PDF upload
POST /templates/convert/reference — OneDrive item ID, URL, or path
"""

from typing import Optional
from fastapi import APIRouter, UploadFile, File, BackgroundTasks, HTTPException

from ..schemas.requests import ConvertReferenceRequest
from ..schemas.responses import JobInitResponse
from ...services.preprocessor.preprocessor import Preprocessor
from ...services.job_manager import job_manager, JobStatus
from ...runner import convert_pdf

router = APIRouter(prefix="/templates/convert", tags=["Template Conversion"])

preprocessor = Preprocessor()


async def _run_pipeline_background(
    source_type: str,
    source_ref,
    access_token: Optional[str] = None,
    publish_to_onedrive: bool = False,
    onedrive_folder: str = "/templates",
    template_filename: Optional[str] = None,
    job_id: Optional[str] = None,
):
    """Background task that runs the full pipeline."""
    try:
        await convert_pdf(
            source_type=source_type,
            source_ref=source_ref,
            access_token=access_token,
            publish_to_onedrive=publish_to_onedrive,
            onedrive_folder=onedrive_folder,
            template_filename=template_filename,
        )
    except Exception as e:
        # convert_pdf already updates job_manager on failure
        pass


@router.post("/upload", response_model=JobInitResponse)
async def convert_upload(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    publish_to_onedrive: bool = False,
    onedrive_folder: str = "/templates",
    template_filename: Optional[str] = None,
    access_token: Optional[str] = None,
):
    """
    Accept a PDF via direct file upload.
    Returns immediately with a job_id. Poll /templates/jobs/{job_id} for status.
    """
    # Read file bytes upfront (UploadFile can't be read in background task after response)
    file_bytes = await file.read()
    filename = file.filename

    # Quick preprocess to get job_id (content-hash based)
    artifacts = await preprocessor.process(
        source_type="upload",
        source_ref=file_bytes,
    )

    job_id = artifacts.job_id
    job_manager.create_job(job_id)

    # Spawn background pipeline (it will skip preprocess since cache exists)
    background_tasks.add_task(
        _run_pipeline_background,
        source_type="upload",
        source_ref=file_bytes,
        access_token=access_token,
        publish_to_onedrive=publish_to_onedrive,
        onedrive_folder=onedrive_folder,
        template_filename=template_filename or filename,
        job_id=job_id,
    )

    return JobInitResponse(job_id=job_id, status="pending")


@router.post("/reference", response_model=JobInitResponse)
async def convert_reference(
    background_tasks: BackgroundTasks,
    req: ConvertReferenceRequest,
):
    """
    Accept a PDF via OneDrive item ID, URL, or local path.
    Returns immediately with a job_id. Poll /templates/jobs/{job_id} for status.
    """
    # Quick preprocess to get job_id
    try:
        artifacts = await preprocessor.process(
            source_type=req.source_type,
            source_ref=req.source_ref,
            access_token=req.access_token,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    job_id = artifacts.job_id
    job_manager.create_job(job_id)

    # Spawn background pipeline
    background_tasks.add_task(
        _run_pipeline_background,
        source_type=req.source_type,
        source_ref=req.source_ref,
        access_token=req.access_token,
        publish_to_onedrive=req.publish_to_onedrive,
        onedrive_folder=req.onedrive_folder,
        template_filename=req.template_filename,
        job_id=job_id,
    )

    return JobInitResponse(job_id=job_id, status="pending")
