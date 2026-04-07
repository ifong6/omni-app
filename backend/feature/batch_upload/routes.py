"""
Flask Blueprint for unified batch upload API.

Handles both single-file and multi-file uploads through the same endpoints.
A batch of 1 file is semantically identical to a "single file upload."
"""
from __future__ import annotations

import time
from typing import Any, Dict, List

from flask import Blueprint, request, jsonify
from shared.constants import BATCH_MAX_FILES
from api.utils import allowed_file, save_upload_to_temp, is_valid_uuid

from .batch_upload import detect_files, complete_batch, get_batch_status
from .detection import NUMBERING_JOBS_CACHE, evict_expired_jobs
from .logging_context import get_batch_logger

logger = get_batch_logger(__name__)

batch_upload_bp = Blueprint("batch_upload", __name__, url_prefix="/api/upload")


@batch_upload_bp.route("/detect", methods=["POST"])
def unified_detect():
    """
    Unified Stage 1: Accept 1+ files, detect numbering for each.

    Multipart form:
        - files[] or file: 1 to BATCH_MAX_FILES PDF files
        - user_id: UUID (required)

    Returns 200:
        { batch_id, jobs: [{job_id, detected_doc_type, ...}], errors?: [...] }
    """
    evict_expired_jobs()

    # Accept both "files[]" (batch) and "file" (single) form keys
    files = request.files.getlist("files[]")
    if not files:
        files = request.files.getlist("files")
    if not files:
        single = request.files.get("file")
        if single:
            files = [single]
    if not files:
        return jsonify({"error": "No files provided"}), 400
    if len(files) > BATCH_MAX_FILES:
        return jsonify({"error": f"Maximum {BATCH_MAX_FILES} files per batch"}), 400

    user_id = request.form.get("user_id")
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "A valid user_id (UUID) is required"}), 400

    # Save all files to temp
    file_temps = []
    for f in files:
        filename = f.filename or ""
        # Skip Excel lock files (~$filename.xlsx) created when a workbook is open
        if filename.startswith("~$"):
            continue
        if not filename or not allowed_file(filename):
            return jsonify({"error": f"Unsupported file: {filename}"}), 400
        temp_path = save_upload_to_temp(f)
        file_temps.append((temp_path, filename))

    batch_id, results, errors = detect_files(file_temps, user_id)

    if not results:
        return jsonify({"error": "All files failed detection", "errors": errors}), 400

    response: Dict[str, Any] = {"batch_id": batch_id, "jobs": results}
    if errors:
        response["errors"] = errors

    return jsonify(response), 200


@batch_upload_bp.route("/refine", methods=["POST"])
def refine_numbering():
    """
    Feedback loop: refine a detected numbering pattern using LLM.

    JSON Body:
        - job_id: UUID returned by /detect (required)
        - field_key: Which numbering field to refine (required if >1 field)
        - feedback: Natural-language description of the issue (required)

    Returns 200:
        { refined_numbering: {...}, iteration: int }
    """
    evict_expired_jobs()

    body = request.get_json(silent=True) or {}
    job_id = body.get("job_id")
    field_key = body.get("field_key")
    feedback = body.get("feedback")

    if not job_id:
        return jsonify({"error": "job_id is required"}), 400
    if not feedback or not feedback.strip():
        return jsonify({"error": "feedback is required"}), 400

    job = NUMBERING_JOBS_CACHE.get(job_id)
    if not job:
        return jsonify({"error": "Job expired or not found"}), 404

    all_numbering = job.get("detected_numbering", {})
    if not all_numbering:
        return jsonify({"error": "No numbering patterns detected for this job"}), 400

    # Default to single field if only one exists
    if not field_key:
        if len(all_numbering) == 1:
            field_key = next(iter(all_numbering))
        else:
            return jsonify({
                "error": "field_key is required when multiple numbering fields exist",
                "available_fields": list(all_numbering.keys()),
            }), 400

    current_numbering = all_numbering.get(field_key)
    if not current_numbering:
        return jsonify({
            "error": f"No numbering detected for field '{field_key}'",
            "available_fields": list(all_numbering.keys()),
        }), 404

    from feature.template_engine.prompts.numbering_refinement import (
        MAX_REFINEMENT_ITERATIONS,
    )
    history: List[Dict[str, Any]] = job.get("refinement_history", [])
    if len(history) >= MAX_REFINEMENT_ITERATIONS:
        return jsonify({
            "error": f"Maximum refinement iterations ({MAX_REFINEMENT_ITERATIONS}) reached. "
                     "Please edit the pattern manually.",
            "iteration": len(history),
        }), 429

    try:
        from feature.template_engine.prompts.numbering_refinement import (
            refine_numbering_pattern,
        )

        example_value = current_numbering.get("example_value", "")
        current_pattern = current_numbering.get("format_pattern", "")

        refined = refine_numbering_pattern(
            example_value=example_value,
            current_pattern=current_pattern,
            current_segments=current_numbering.get("segments", []),
            user_feedback=feedback.strip(),
            refinement_history=history,
        )

        # Update cache with refined fields
        current_numbering["format_pattern"] = refined.format_pattern
        current_numbering["segments"] = [
            seg.model_dump() for seg in refined.segments
        ]
        current_numbering["explanation"] = refined.explanation
        history.append({
            "field_key": field_key,
            "feedback": feedback.strip(),
            "pattern": refined.format_pattern,
            "explanation": refined.explanation,
            "segments": [seg.model_dump() for seg in refined.segments],
            "timestamp": time.time(),
        })
        job["refinement_history"] = history
        NUMBERING_JOBS_CACHE.persist(job_id)

        logger.info(
            "Refinement #%d for job=%s field=%s: %s -> %s",
            len(history), job_id, field_key,
            current_pattern, refined.format_pattern,
        )

        return jsonify({
            "refined_numbering": current_numbering,
            "iteration": len(history),
        }), 200

    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except RuntimeError as e:
        logger.exception("LLM refinement failed for job=%s", job_id)
        return jsonify({"error": str(e)}), 502
    except Exception as e:
        logger.exception("Unexpected error during refinement for job=%s", job_id)
        return jsonify({"error": f"Refinement failed: {str(e)}"}), 500


@batch_upload_bp.route("/complete", methods=["POST"])
def unified_complete():
    """
    Unified Stage 2: Confirm numbering and start pipeline(s).

    JSON Body:
        { batch_id: str, jobs: [{job_id, template_name, numbering?}] }

    Returns 202:
        { batch_id, status: "running" }
    """
    body = request.get_json(silent=True) or {}
    batch_id = body.get("batch_id")
    jobs_input = body.get("jobs", [])

    if not batch_id or not jobs_input:
        return jsonify({"error": "batch_id and jobs are required"}), 400

    try:
        complete_batch(batch_id, jobs_input)
    except KeyError as e:
        return jsonify({"error": str(e)}), 404
    except ValueError as e:
        status = 409 if "already exists" in str(e) else 400
        return jsonify({"error": str(e)}), status

    return jsonify({"batch_id": batch_id, "status": "running"}), 202


@batch_upload_bp.route("/status/<batch_id>", methods=["GET"])
def batch_status(batch_id: str):
    """
    Poll batch progress (works for both single-file and multi-file batches).

    Returns 200:
        { batch_id, status, progress: {completed, running, failed, total}, jobs: [...] }
    """
    result = get_batch_status(batch_id)
    if not result:
        return jsonify({"error": "Batch not found"}), 404
    return jsonify(result), 200
