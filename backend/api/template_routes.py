import os
from uuid import UUID
from typing import Optional
from flask import Blueprint, request, jsonify
from shared.constants import DEFAULT_DOC_TYPE


def is_valid_uuid(value: str) -> bool:
    """Check if a string is a valid UUID."""
    try:
        UUID(value)
        return True
    except (ValueError, TypeError):
        return False
from feature.template_engine.debug_loggers.extract_debug_helpers import log_extract_debug

from feature.template_engine.service import (
    extract_template_usecase,
    list_templates_usecase,
    get_template_usecase,
    delete_template_usecase,
    autofill_usecase,
)
from api.template_parser_v2_service import extract_template_v2_usecase
from shared.constants import VALID_DOC_TYPES
from api.utils import allowed_file, save_upload_to_temp, cleanup_file


template_bp = Blueprint("template", __name__, url_prefix="/api")

def _get_user_id_from_request(*, source: str) -> Optional[str]:
    """Get user_id from request (frontend should pass Supabase session user.id)."""
    if source == "form":
        return request.form.get("user_id")
    if source == "args":
        return request.args.get("user_id")
    return None


@template_bp.route("/extract/template", methods=["POST"])
def extract_template():
    """
    Extract template structure from a document and save to database.

    Form Data:
        - file: PDF or image file (PNG, JPEG, GIF, WebP, SVG) (required)
        - user_id: UUID of the user (required)
        - doc_type: Document type, default 'quotation' (optional)
        - template_name: Custom template name (optional)

    Returns:
        JSON with created template including fields
    """
    # #region agent log
    log_extract_debug("extract_template endpoint received request", {
        "form_data": request.form.to_dict(),
        "files": list(request.files.keys()),
        "hypothesisId": "E"
    })
    # #endregion agent log
    # Validate file
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Unsupported file type. Allowed: PDF, PNG, JPEG, GIF, WebP, SVG"}), 400

    # Get required parameters
    user_id = _get_user_id_from_request(source="form")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    # Get optional parameters
    doc_type = request.form.get("doc_type", DEFAULT_DOC_TYPE)
    template_name = request.form.get("template_name")

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = extract_template_usecase(
            pdf_path=temp_path,
            user_id=user_id,
            doc_type=doc_type,
            template_name=template_name,
        )
        return jsonify(payload), status
    except Exception as e:
        return jsonify({"error": f"An unexpected error occurred: {str(e)}"}), 500
    finally:
        cleanup_file(temp_path)


@template_bp.route("/extract/template-v2", methods=["POST"])
def extract_template_v2():
    """
    Extract template using document-template-parser LangGraph pipeline.

    Form Data:
        - file: PDF or image file (required)
        - user_id: UUID of the user (required)
        - doc_type: Optional fallback document type
        - template_name: Optional template name
    """
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400
    if not allowed_file(file.filename):
        return jsonify({"error": "Unsupported file type. Allowed: PDF, PNG, JPEG, GIF, WebP, SVG"}), 400

    user_id = _get_user_id_from_request(source="form")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    doc_type = request.form.get("doc_type", DEFAULT_DOC_TYPE)
    template_name = request.form.get("template_name")

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = extract_template_v2_usecase(
            pdf_path=temp_path,
            user_id=user_id,
            doc_type=doc_type,
            template_name=template_name,
        )
        return jsonify(payload), status
    except Exception as e:
        return jsonify({"error": f"An unexpected error occurred: {str(e)}"}), 500
    finally:
        cleanup_file(temp_path)


@template_bp.route("/templates", methods=["GET"])
def get_templates():
    """
    List templates for a user with optional filtering.

    Query Parameters:
        - user_id: UUID of the user (required)
        - doc_type: Filter by document type (optional)

    Returns:
        JSON with list of templates
    """
    user_id = _get_user_id_from_request(source="args")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    doc_type = request.args.get("doc_type")

    payload, status = list_templates_usecase(
        user_id=user_id,
        doc_type=doc_type,
    )
    return jsonify(payload), status


@template_bp.route("/templates/<template_id>", methods=["GET"])
def get_template(template_id: str):
    """
    Get a single template by ID.

    Path Parameters:
        - template_id: UUID of the template

    Returns:
        JSON with template details including fields
    """
    if not is_valid_uuid(template_id):
        return jsonify({
            "error": "template_id must be a valid UUID",
            "hint": "Did you pass template_name by accident?"
        }), 400
    payload, status = get_template_usecase(template_id=template_id)
    return jsonify(payload), status


@template_bp.route("/templates/<template_id>", methods=["DELETE"])
def remove_template(template_id: str):
    """
    Delete a template and all its fields.

    Path Parameters:
        - template_id: UUID of the template

    Returns:
        JSON with success message
    """
    if not is_valid_uuid(template_id):
        return jsonify({
            "error": "template_id must be a valid UUID",
            "hint": "Did you pass template_name by accident?"
        }), 400
    payload, status = delete_template_usecase(template_id=template_id)
    return jsonify(payload), status


@template_bp.route("/autofill", methods=["POST"])
def autofill_template():
    """
    Extract data from a document and fill a template.

    Uses taxonomy-based routing to find the appropriate template:
    1. If template_id is provided, uses that specific template
    2. Otherwise, finds a template matching (user_id, doc_type)

    Form Data:
        - file: PDF or image file (PNG, JPEG, etc.) to extract data from (required)
        - user_id: UUID of the user (required)
        - doc_type: Document type, default 'quotation' (optional)
        - template_id: Specific template to use (optional)

    Returns:
        JSON with filled template and extracted data
    """
    # Validate file
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Unsupported file type. Allowed: PDF, PNG, JPEG, GIF, WebP, SVG"}), 400

    # Get required parameters
    user_id = _get_user_id_from_request(source="form")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    # Get optional parameters
    doc_type = request.form.get("doc_type", DEFAULT_DOC_TYPE)
    template_id = request.form.get("template_id")

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = autofill_usecase(
            pdf_path=temp_path,
            user_id=user_id,
            doc_type=doc_type,
            template_id=template_id,
        )
        return jsonify(payload), status
    finally:
        cleanup_file(temp_path)


# Health check for templates service
@template_bp.route("/templates/health", methods=["GET"])
def templates_health():
    """
    Health check endpoint for the templates service.
    
    Returns:
        JSON with service status and valid enum values
    """
    return jsonify({
        "status": "healthy",
        "service": "templates",
        "valid_domains": ["engineering_finance"],
        "valid_doc_types": VALID_DOC_TYPES,
        "valid_field_types": ["text", "date", "currency", "number", "table"],
    }), 200
