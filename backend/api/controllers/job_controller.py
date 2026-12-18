"""Job upload API controller.

Endpoints for uploading job lists, confirming detected jobs, and listing stored jobs.
"""

import json
import logging
import re
import uuid
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List

from fastapi import APIRouter, UploadFile, File, HTTPException, Form
from pydantic import BaseModel, Field

from feature.job_no_pattern_detector.services.job_list_parser import parse_job_list
from feature.job_no_pattern_detector.services.job_detector import detect_jobs
from storage.job_store import job_store
from storage.tinydb_job_store import job_db
from models.job import Job
from util_services.llm_wrapper import invoke_llm
from shared.constants import JOB_STORAGE_DIR
from util_services.prompt_registry import find_job_type

logger = logging.getLogger(__name__)

# ------------------------------------------------------------ #
#                      Router Setup                            #
# ------------------------------------------------------------ #

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


# ------------------------------------------------------------ #
#                      Request/Response Models                 #
# ------------------------------------------------------------ #

class UploadResponse(BaseModel):
    """Response from job upload endpoint."""
    upload_id: str = Field(description="Session ID for this upload")
    jobs_detected: int = Field(description="Number of parent jobs detected")
    total_items: int = Field(description="Total number of job items across all jobs")
    jobs: List[Dict[str, Any]] = Field(description="Preview of detected jobs")
    format_pattern: str = Field(description="Detected job numbering pattern with {job_type} placeholder")
    detected_prefix: str = Field(description="Actual detected prefix (e.g., 'JICP', 'INV', 'Q')")
    explanation: str = Field(default="", description="Explanation of the detected numbering pattern")
    segments: List[Dict[str, Any]] = Field(default_factory=list, description="Pattern segment breakdown")


class ConfirmRequest(BaseModel):
    """Request to confirm and save detected jobs."""
    upload_id: str = Field(description="Upload session ID from /upload endpoint")


class ConfirmResponse(BaseModel):
    """Response from job confirm endpoint."""
    success: bool
    jobs_created: int = Field(description="Number of parent jobs saved")
    total_items: int = Field(description="Total number of job items saved")


class ListJobsResponse(BaseModel):
    """Response from list jobs endpoint."""
    jobs: List[Dict[str, Any]] = Field(description="List of all stored jobs")
    total: int = Field(description="Total number of jobs")


class RefinePatternRequest(BaseModel):
    """Request to refine job numbering pattern."""
    upload_id: str = Field(description="Upload session ID")
    feedback: str = Field(description="Natural-language feedback for pattern refinement")


class RefinedSegment(BaseModel):
    """A single segment of a refined pattern."""
    role: str = Field(description="Segment role: prefix, year, sequence, etc.")
    value: str = Field(default="", description="Literal value for static segments")
    padding: int = Field(default=0, description="Zero-padding width for numeric segments")
    separator_after: str = Field(default="", description="Separator after this segment")


class RefinePatternResponse(BaseModel):
    """Response from pattern refinement."""
    refined_pattern: str = Field(description="Refined format pattern")
    segments: List[RefinedSegment] = Field(description="Pattern segments breakdown")
    explanation: str = Field(description="AI explanation of the refinement")
    jobs: List[Dict[str, Any]] = Field(description="Jobs with updated job_no values")
    iteration: int = Field(description="Refinement iteration count")


# ------------------------------------------------------------ #
#                      LLM Explanation Models                  #
# ------------------------------------------------------------ #

class JobPatternSegment(BaseModel):
    """A single segment of a job number pattern (LLM response schema)."""
    role: str = Field(description="Segment role: prefix, year, sequence, custom")
    value: str = Field(default="", description="Literal value for static segments (e.g. 'JICP')")
    padding: int = Field(default=0, description="Zero-padding width for numeric segments")
    separator_after: str = Field(default="", description="Separator after this segment (e.g. '-')")


class JobPatternExplanation(BaseModel):
    """LLM response for job pattern explanation."""
    segments: List[JobPatternSegment] = Field(description="Decomposed segments of the pattern")
    explanation: str = Field(description="2-3 sentence explanation of the pattern")


def _generate_pattern_explanation(
    format_pattern: str,
    example_job_no: str,
    detected_prefix: str,
) -> JobPatternExplanation:
    """Generate LLM explanation of job numbering pattern.

    Falls back to deterministic output on LLM failure so the upload
    endpoint never breaks because of explanation generation.
    """
    try:
        prompt = f"""Analyze this job numbering pattern and explain it.

Example job number: {example_job_no}
Format pattern: {format_pattern}
Detected prefix: {detected_prefix}

Decompose the example into segments with these roles:
- **prefix**: Fixed literal string that never changes (e.g., "{detected_prefix}")
- **year**: A year value (2-digit like "25" for 2025, or 4-digit)
- **sequence**: An auto-incrementing number (parent job no. or item no.)
  Set padding to the digit count (e.g. "01" has padding=2, "1" has padding=1)

For each segment provide:
- role: one of prefix, year, sequence
- value: the literal text for prefix segments, empty string for dynamic segments
- padding: digit count for numeric segments, 0 for non-numeric
- separator_after: the character immediately after this segment (e.g. "-"), empty if last

Example decomposition for "{detected_prefix}-25-01-1":
  prefix "{detected_prefix}" sep "-", year (padding=2) sep "-", sequence (padding=2) sep "-", sequence (padding=1) sep ""

Write a 2-3 sentence explanation describing what each part of the pattern represents.
End by asking: "Would you like to adjust this pattern?"
"""
        return invoke_llm(prompt=prompt, response_model=JobPatternExplanation)
    except Exception as e:
        logger.warning(f"[STEP 7] LLM explanation failed, using fallback: {e}")
        return _fallback_explanation(example_job_no, detected_prefix)


def _fallback_explanation(
    example_job_no: str,
    detected_prefix: str,
) -> JobPatternExplanation:
    """Deterministic fallback when LLM explanation fails."""
    parts = example_job_no.split('-')
    segments: List[JobPatternSegment] = []
    if len(parts) >= 4:
        segments = [
            JobPatternSegment(role="prefix", value=detected_prefix, padding=0, separator_after="-"),
            JobPatternSegment(role="year", value="", padding=len(parts[1]), separator_after="-"),
            JobPatternSegment(role="sequence", value="", padding=len(parts[2]), separator_after="-"),
            JobPatternSegment(role="sequence", value="", padding=len(parts[3]), separator_after=""),
        ]
    explanation = (
        f"Detected prefix \"{detected_prefix}\" from the document. "
        f"Pattern: 2-digit year, zero-padded parent job number, and sequential item number. "
        f"Would you like to adjust this pattern?"
    )
    return JobPatternExplanation(segments=segments, explanation=explanation)


# ------------------------------------------------------------ #
#                      In-Memory Upload Cache                  #
# ------------------------------------------------------------ #

# In-memory cache for upload preview (upload_id -> jobs)
# TTL: 30 minutes (same pattern as template_controller.py)
UPLOAD_CACHE_TTL_SECONDS = 1800  # 30 minutes
UPLOAD_JOBS_CACHE: Dict[str, Dict[str, Any]] = {}


def _evict_expired_uploads() -> None:
    """Remove expired upload sessions from cache.

    Called at the start of cache-touching endpoints to prevent accumulation.
    """
    now = time.time()
    expired_ids = [
        uid for uid, session in UPLOAD_JOBS_CACHE.items()
        if session.get("expires_at", 0) < now
    ]

    for uid in expired_ids:
        session = UPLOAD_JOBS_CACHE.pop(uid, None)
        if session:
            # Clean up temp file if it exists
            temp_path = session.get("temp_file_path")
            if temp_path and Path(temp_path).exists():
                try:
                    Path(temp_path).unlink()
                    logger.debug(f"Cleaned up temp file: {temp_path}")
                except Exception as e:
                    logger.warning(f"Failed to clean up temp file {temp_path}: {e}")

            logger.info(f"Evicted expired upload session: {uid}")


def _save_temp_file(file: UploadFile) -> str:
    """
    Save uploaded file to temp location.

    Args:
        file: Uploaded file from FastAPI

    Returns:
        Absolute path to saved temp file

    Raises:
        ValueError: If file format is unsupported
    """
    # Validate file extension
    filename = file.filename or "unknown"
    suffix = Path(filename).suffix.lower()

    if suffix not in ['.xlsx', '.pdf', '.jpg', '.jpeg', '.png']:
        raise ValueError(
            f"Unsupported file format: {suffix}. "
            "Supported formats: .xlsx, .pdf, .jpg, .jpeg, .png"
        )

    # Generate temp file path
    temp_dir = Path("/tmp")
    temp_filename = f"job_upload_{uuid.uuid4().hex}{suffix}"
    temp_path = temp_dir / temp_filename

    # Save file
    try:
        with open(temp_path, "wb") as f:
            content = file.file.read()
            f.write(content)

        logger.info(f"Saved temp file: {temp_path}")
        return str(temp_path)

    except Exception as e:
        logger.error(f"Failed to save temp file: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save uploaded file: {str(e)}"
        )


# ------------------------------------------------------------ #
#                      Pattern Persistence                     #
# ------------------------------------------------------------ #

def _build_validation_regex(segments: list, detected_prefix: str) -> str:
    """Build regex from segments for job_no format validation.

    CRUD tools can use this regex to verify that a job_no matches
    the registered pattern before inserting into the database.
    """
    parts = []
    for seg in segments:
        sep = re.escape(seg.get("separator_after", ""))
        if seg["role"] == "prefix":
            parts.append(re.escape(seg["value"]) + sep)
        elif seg["role"] == "year":
            parts.append(f"\\d{{{seg['padding']}}}" + sep)
        elif seg["role"] == "sequence":
            pad = seg.get("padding", 1)
            parts.append(f"\\d{{{pad},}}" + sep)
        else:
            parts.append(".+" + sep)
    return "^" + "".join(parts) + "$"


def _job_type_for_prefix(prefix: str) -> str:
    """Job type id for a job-number prefix (omni-staged.yaml -> job_types), or ""."""
    jt = find_job_type(prefix)
    return jt.id if jt else ""


def _save_pattern_to_file(
    jobs: List[Job],
    detected_prefix: str,
    format_pattern: str,
    segments: list,
    filename: str,
    job_type: str | None = None,
) -> Path:
    """Persist jobs + pattern metadata to job_storage/ as JSON.

    The output file is structured for CRUD validation:
    - job_type: "design" | "inspection" — drives finance_agent registry lookup
    - validation_regex: regex to verify job_no format
    - segments: machine-readable pattern breakdown
    - last_sequence: highest parent_no for auto-increment baseline
    """
    JOB_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    # Compute last sequence from jobs
    max_parent_no = max((int(j.no) for j in jobs), default=0)
    year_code = ""
    if jobs and jobs[0].job_items:
        job_parts = jobs[0].job_items[0].job_no.split("-")
        if len(job_parts) >= 2:
            year_code = job_parts[1]

    resolved_job_type = (job_type or "").strip().upper() or _job_type_for_prefix(detected_prefix)

    data = {
        "job_type": resolved_job_type,
        "detected_prefix": detected_prefix,
        "format_pattern": format_pattern,
        "validation_regex": _build_validation_regex(segments, detected_prefix),
        "segments": segments,
        "last_sequence": {
            "parent_no": max_parent_no,
            "year_code": year_code,
        },
        "source_file": filename,
        "saved_at": datetime.now().isoformat(),
        "jobs": [job.to_dict() for job in jobs],
    }

    safe_prefix = detected_prefix.replace("/", "_").replace("\\", "_")
    out_path = JOB_STORAGE_DIR / f"{safe_prefix}_pattern.json"
    out_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return out_path


# ------------------------------------------------------------ #
#                      Endpoints                               #
# ------------------------------------------------------------ #

@router.post("/upload", response_model=UploadResponse)
async def upload_job_list(file: UploadFile = File(...)):
    """
    Upload a job list file and detect jobs with preview.

    Supported formats: Excel (.xlsx), PDF, images (.jpg, .png)

    The uploaded file is parsed to markdown, then an LLM extracts
    the hierarchical job structure. Jobs are cached for 30 minutes
    pending user confirmation via /confirm endpoint.

    Args:
        file: Uploaded job list file

    Returns:
        UploadResponse with upload_id and detected jobs preview

    Raises:
        HTTPException 400: Invalid file format
        HTTPException 500: Processing error (parsing, LLM, etc.)
    """
    # Clean up expired sessions
    _evict_expired_uploads()

    logger.info(f"[STEP 1] Saving uploaded file: {file.filename}")

    try:
        # Step 1: Save to temp location
        temp_path = _save_temp_file(file)

        # Step 2: Parse file to markdown table
        suffix = Path(file.filename or '').suffix.lower()
        logger.info(f"[STEP 2] Parsing file to markdown (format: {suffix})")
        try:
            markdown = await parse_job_list(temp_path)
            logger.info(f"[STEP 2] Parse complete — {len(markdown)} chars of markdown extracted")
        except (ValueError, FileNotFoundError) as e:
            raise HTTPException(status_code=400, detail=str(e))
        except RuntimeError as e:
            logger.error(f"Parser configuration error: {e}")
            raise HTTPException(status_code=500, detail=str(e))
        except Exception as e:
            logger.error(f"Failed to parse file: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to parse job list file: {str(e)}"
            )

        # Step 3-6: Detect jobs with LLM pipeline
        logger.info("[STEP 3-6] Detecting jobs via LLM pipeline...")
        try:
            jobs, detected_prefix = await detect_jobs(markdown)
            logger.info(f"[STEP 3-6] Detection complete — {len(jobs)} parent jobs, prefix: \"{detected_prefix}\"")
        except Exception as e:
            logger.error(f"Job detection failed: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to detect jobs from file: {str(e)}"
            )

        # Step 4: Generate upload session ID and cache jobs
        upload_id = str(uuid.uuid4())
        UPLOAD_JOBS_CACHE[upload_id] = {
            "jobs": jobs,
            "detected_prefix": detected_prefix,  # Store detected prefix for regeneration
            "temp_file_path": temp_path,
            "filename": file.filename,
            "expires_at": time.time() + UPLOAD_CACHE_TTL_SECONDS
        }

        # Step 7: Extract format pattern and generate LLM explanation
        logger.info("[STEP 7] Extracting format pattern and generating explanation via LLM")
        if jobs and jobs[0].job_items:
            example_job_no = jobs[0].job_items[0].job_no
            format_pattern = _extract_pattern_from_example(example_job_no, jobs)
        else:
            example_job_no = ""
            format_pattern = "{job_type}-{year:2d}-{parent_no:2d}-{item_no:1d}"

        pattern_info = _generate_pattern_explanation(format_pattern, example_job_no, detected_prefix)
        explanation = pattern_info.explanation
        segments = [seg.model_dump() for seg in pattern_info.segments]
        logger.info(f"[STEP 7] Explanation generated — {len(segments)} segments")

        # Store segments in cache for refinement endpoint
        UPLOAD_JOBS_CACHE[upload_id]["segments"] = segments

        # Build response
        total_items = sum(job.total_items for job in jobs)

        logger.info(
            f"[DONE] Job detection pipeline complete — "
            f"session={upload_id}, {len(jobs)} jobs, {total_items} items, "
            f"pattern={format_pattern}, prefix={detected_prefix}"
        )

        return UploadResponse(
            upload_id=upload_id,
            jobs_detected=len(jobs),
            total_items=total_items,
            jobs=[job.to_dict() for job in jobs],
            format_pattern=format_pattern,
            detected_prefix=detected_prefix,
            explanation=explanation,
            segments=segments,
        )

    except HTTPException:
        # Re-raise HTTPException as-is
        raise
    except Exception as e:
        logger.exception("Unexpected error during job upload")
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error: {str(e)}"
        )


@router.post("/confirm", response_model=ConfirmResponse)
async def confirm_jobs(request: ConfirmRequest):
    """
    Confirm and save detected jobs to storage.

    This endpoint persists the jobs that were previewed from the
    /upload endpoint. The upload session is then removed from cache.

    Args:
        request: ConfirmRequest with upload_id

    Returns:
        ConfirmResponse with save confirmation

    Raises:
        HTTPException 404: Upload session not found (expired or invalid)
        HTTPException 500: Storage error
    """
    # Clean up expired sessions
    _evict_expired_uploads()

    logger.info(f"Confirming job upload: {request.upload_id}")

    # Retrieve jobs from cache
    session = UPLOAD_JOBS_CACHE.pop(request.upload_id, None)

    if not session:
        logger.warning(f"Upload session not found: {request.upload_id}")
        raise HTTPException(
            status_code=404,
            detail="Upload session not found or expired. Please upload again."
        )

    jobs: List[Job] = session["jobs"]
    temp_path = session.get("temp_file_path")

    try:
        # Save jobs to in-memory store
        job_store.save_batch(jobs)

        # Also persist each job item into the TinyDB store so it surfaces on the dashboard.
        detected_prefix_for_store = session.get("detected_prefix", "JOB")
        resolved_job_type = (
            (session.get("job_type") or "").strip()
            or _job_type_for_prefix(detected_prefix_for_store)
        ).upper()
        for parent in jobs:
            for item in parent.job_items:
                try:
                    job_db.create({
                        "job_no": item.job_no,
                        "job_type": resolved_job_type,
                        "title": item.title or parent.title,
                        "client": "",
                        "status": parent.status or "NEW",
                    })
                except Exception as e:
                    logger.warning(
                        f"Failed to persist job_no={item.job_no} to TinyDB (non-fatal): {e}"
                    )

        total_items = sum(job.total_items for job in jobs)

        logger.info(
            f"Saved {len(jobs)} jobs ({total_items} items) "
            f"from session {request.upload_id}"
        )

        # Persist pattern + jobs to local JSON for CRUD validation
        detected_prefix = session.get("detected_prefix", "JOB")
        format_pattern = (
            _extract_pattern_from_example(jobs[0].job_items[0].job_no, jobs)
            if jobs and jobs[0].job_items
            else ""
        )
        try:
            saved_path = _save_pattern_to_file(
                jobs=jobs,
                detected_prefix=detected_prefix,
                format_pattern=format_pattern,
                segments=session.get("segments", []),
                filename=session.get("filename", "unknown"),
                job_type=session.get("job_type"),
            )
            logger.info(f"Pattern + jobs persisted to: {saved_path}")
        except Exception as e:
            logger.warning(f"Failed to persist pattern file (non-fatal): {e}")

        # Clean up temp file
        if temp_path and Path(temp_path).exists():
            try:
                Path(temp_path).unlink()
                logger.debug(f"Cleaned up temp file: {temp_path}")
            except Exception as e:
                logger.warning(f"Failed to clean up temp file: {e}")

        return ConfirmResponse(
            success=True,
            jobs_created=len(jobs),
            total_items=total_items
        )

    except Exception as e:
        logger.exception("Failed to save jobs to storage")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save jobs: {str(e)}"
        )


@router.get("/pattern-exists/{prefix}")
def pattern_exists(prefix: str):
    """Check if a pattern file exists for the given prefix."""
    safe_prefix = prefix.replace("/", "_").replace("\\", "_")
    path = JOB_STORAGE_DIR / f"{safe_prefix}_pattern.json"
    return {"exists": path.is_file()}


@router.get("/list", response_model=ListJobsResponse)
def list_jobs():
    """
    List all stored jobs.

    Returns all jobs currently in the job store (in-memory for MVP).

    Returns:
        ListJobsResponse with all jobs and count
    """
    try:
        jobs = job_store.list_jobs()

        logger.info(f"Listing {len(jobs)} jobs")

        return ListJobsResponse(
            jobs=[job.to_dict() for job in jobs],
            total=len(jobs)
        )

    except Exception as e:
        logger.exception("Failed to list jobs")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list jobs: {str(e)}"
        )


@router.post("/refine-pattern", response_model=RefinePatternResponse)
async def refine_job_pattern(request: RefinePatternRequest):
    """
    Refine job numbering pattern using LLM feedback.

    Takes user's natural-language feedback about the pattern and returns
    a refined version with regenerated job_no values for all jobs.

    Args:
        request: RefinePatternRequest with upload_id and feedback

    Returns:
        RefinePatternResponse with refined pattern and updated jobs

    Raises:
        HTTPException 404: Upload session not found or expired
        HTTPException 500: LLM or processing error
    """
    # Clean up expired sessions
    _evict_expired_uploads()

    logger.info(f"Refining pattern for upload: {request.upload_id}")

    # Retrieve session from cache
    session = UPLOAD_JOBS_CACHE.get(request.upload_id)
    if not session:
        logger.warning(f"Upload session not found: {request.upload_id}")
        raise HTTPException(
            status_code=404,
            detail="Upload session not found or expired. Please upload again."
        )

    jobs: List[Job] = session["jobs"]
    detected_prefix = session.get("detected_prefix", "JOB")  # Get stored prefix

    # Get refinement history (initialize if first refinement)
    history = session.get("refinement_history", [])

    # Extract current pattern from first job item
    if not jobs or not jobs[0].job_items:
        raise HTTPException(
            status_code=400,
            detail="No jobs found in upload session"
        )

    example_job_no = jobs[0].job_items[0].job_no

    # For POC: simple pattern extraction (can improve later)
    # Assume pattern like: PREFIX-YEAR-PARENT-ITEM
    current_pattern = _extract_pattern_from_example(example_job_no, jobs)

    try:
        # Import LLM refinement function
        from feature.template_engine.prompts.numbering_refinement import refine_numbering_pattern

        # Call LLM to refine pattern
        refined = refine_numbering_pattern(
            example_value=example_job_no,
            current_pattern=current_pattern,
            current_segments=session.get("segments", []),
            user_feedback=request.feedback.strip(),
            refinement_history=history,
        )

        # Regenerate all job_no values with new pattern and detected prefix
        _regenerate_job_numbers(jobs, refined.format_pattern, detected_prefix=detected_prefix)

        # Update cache
        session["jobs"] = jobs
        history.append({
            "feedback": request.feedback.strip(),
            "pattern": refined.format_pattern,
            "explanation": refined.explanation,
            "timestamp": time.time(),
        })
        session["refinement_history"] = history

        logger.info(
            f"Refinement #{len(history)} for upload {request.upload_id}: "
            f"{current_pattern} -> {refined.format_pattern}"
        )

        return RefinePatternResponse(
            refined_pattern=refined.format_pattern,
            segments=[
                RefinedSegment(
                    role=seg.role,
                    value=seg.value,
                    padding=seg.padding,
                    separator_after=seg.separator_after
                )
                for seg in refined.segments
            ],
            explanation=refined.explanation,
            jobs=[job.to_dict() for job in jobs],
            iteration=len(history)
        )

    except Exception as e:
        logger.exception("Pattern refinement failed")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to refine pattern: {str(e)}"
        )


def _extract_pattern_from_example(example: str, jobs: List[Job]) -> str:
    """
    Extract pattern from example job_no.

    Returns pattern with {job_type} placeholder instead of literal prefix.
    This allows users to refine the prefix via feedback UI.
    """
    # For POC: assume pattern is PREFIX-{year}-{parent_no}-{item_no}
    # Example: "JICP-25-01-1" -> "{job_type}-{year:2d}-{parent_no:2d}-{item_no:1d}"

    parts = example.split('-')
    if len(parts) >= 4:
        # Extract padding from actual values (don't use literal prefix)
        year_part = parts[1]
        parent_part = parts[2]
        item_part = parts[3]

        year_padding = len(year_part)
        parent_padding = len(parent_part)
        item_padding = len(item_part)

        # Use {job_type} placeholder instead of literal prefix
        return f"{{job_type}}-{{year:{year_padding}d}}-{{parent_no:{parent_padding}d}}-{{item_no:{item_padding}d}}"

    # Fallback
    return example


def _regenerate_job_numbers(jobs: List[Job], pattern: str, detected_prefix: str = "JOB") -> None:
    """
    Regenerate all job_no values based on new pattern.

    Args:
        jobs: List of Job objects to update
        pattern: New pattern format (e.g., "{job_type}-{year:4d}-{parent_no:2d}-{item_no:1d}")
        detected_prefix: Actual prefix to use (e.g., "JICP", "INV", "Q")
    """
    import re
    from datetime import datetime

    current_year = datetime.now().year

    for job in jobs:
        parent_no = job.no

        for item in job.job_items:
            item_no = item.no

            # Parse pattern and generate job_no
            # Simple implementation for POC
            job_no = pattern

            # Replace {job_type} with actual detected prefix
            job_no = job_no.replace('{job_type}', detected_prefix)

            # Replace other placeholders
            job_no = re.sub(r'\{year:(\d+)d\}', lambda m: str(current_year)[-int(m.group(1)):].zfill(int(m.group(1))), job_no)
            job_no = re.sub(r'\{parent_no:(\d+)d\}', lambda m: parent_no.zfill(int(m.group(1))), job_no)
            job_no = re.sub(r'\{item_no:(\d+)d\}', lambda m: item_no.zfill(int(m.group(1))), job_no)

            # Update job_no
            item.job_no = job_no

    logger.debug(f"Regenerated job numbers for {len(jobs)} jobs using pattern: {pattern} with prefix: {detected_prefix}")
