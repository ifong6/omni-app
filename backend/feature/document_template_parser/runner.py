"""
Runner — direct Python entry point for internal agents.

Usage from other backend nodes:
    from backend.feature.document_template_parser.runner import convert_pdf

    result = await convert_pdf(
        source_type="path",
        source_ref="/data/quote.pdf",
    )
    print(result["jsx"])
"""
import asyncio
import traceback
from typing import Optional, Dict, Any
from fastapi import UploadFile

from .services.preprocessor.preprocessor import Preprocessor
from .services.template_publisher import TemplatePublisher
from .services.job_manager import job_manager, JobStatus
from .graph.workflowBuilder import build_workflow


async def convert_pdf(
    source_type: str,
    source_ref: str | UploadFile | bytes,
    access_token: Optional[str] = None,
    publish_to_onedrive: bool = False,
    onedrive_folder: str = "/templates",
    template_filename: Optional[str] = None,
) -> Dict[str, Any]:
    """
    End-to-end PDF-to-React conversion.

    Args:
        source_type: "upload" | "path" | "url" | "onedrive"
        source_ref: File path, URL, UploadFile, or OneDrive item ID
        access_token: OAuth token (required for OneDrive source/publish)
        publish_to_onedrive: Whether to upload result to OneDrive
        onedrive_folder: Target folder in OneDrive
        template_filename: Custom filename for the template

    Returns:
        dict with keys: job_id, jsx, ssim_score, iterations, publish_info
    """
    preprocessor = Preprocessor()
    publisher = TemplatePublisher()

    # Step 1: Preprocess — normalize input to stored artifacts
    artifacts = await preprocessor.process(
        source_type=source_type,
        source_ref=source_ref,
        access_token=access_token,
    )

    job_id = artifacts.job_id

    # Register job
    job_manager.create_job(job_id)
    job_manager.update_job(job_id, status=JobStatus.PROCESSING, current_step="extract")

    try:
        # Step 2: Run LangGraph pipeline
        workflow = build_workflow()

        initial_state = {
            "job_id": job_id,
            "pdf_ref": artifacts.pdf_ref,
            "screenshot_ref": artifacts.screenshot_ref,
            "metadata": artifacts.metadata,
            "parsed_data": {},
            "layout_scaffold": "",
            "normalized_data": {},
            "validation_report": {},
            "component_cache": {},
            "merged_jsx": None,
            "rendered_image_ref": None,
            "diff_image_ref": None,
            "ssim_score": 0.0,
            "pixel_diff_pct": 0.0,
            "gemini_diagnosis": [],
            "iteration": 0,
            "template_jsx": None,
            "props_schema": {},
            "final_html_ref": None,
            "final_pdf_ref": None,
        }

        final_state = await workflow.ainvoke(initial_state)

        merged_jsx = final_state.get("merged_jsx", "")
        template_jsx = final_state.get("template_jsx", "")
        props_schema = final_state.get("props_schema", {})
        ssim_score = final_state.get("ssim_score", 0.0)
        iteration = final_state.get("iteration", 0)
        final_html_ref = final_state.get("final_html_ref")
        final_pdf_ref = final_state.get("final_pdf_ref")

        # Step 3: Publish
        publish_info = publisher.publish(
            job_id=job_id,
            jsx_code=merged_jsx,
            access_token=access_token if publish_to_onedrive else None,
            folder_path=onedrive_folder,
            filename=template_filename,
            metadata={
                "ssim_score": ssim_score,
                "iterations": iteration,
                "source_type": source_type,
                "props_schema": props_schema,
            },
            template_jsx=template_jsx,
        )

        # Update job status
        job_manager.update_job(
            job_id,
            status=JobStatus.COMPLETED,
            current_step="done",
            iteration=iteration,
            ssim_score=ssim_score,
            result_jsx=template_jsx if template_jsx else merged_jsx, # Return template as main result
            publish_info=publish_info,
        )

        return {
            "job_id": job_id,
            "jsx": template_jsx,
            "props_schema": props_schema,
            "ssim_score": ssim_score,
            "iterations": iteration,
            "publish_info": publish_info,
            "final_html_ref": final_html_ref,
            "final_pdf_ref": final_pdf_ref,
        }

    except Exception as e:
        job_manager.update_job(
            job_id,
            status=JobStatus.FAILED,
            error=traceback.format_exc(),
        )
        raise
