"""
Template API Routes

RESTful API endpoints for template management.
Supports the taxonomy-based template routing system:
- domain: engineering_finance (default)
- service_line: design | inspection
- doc_type: quotation (MVP)

All endpoints require user_id for multi-tenant scoping.
"""
import os
from flask import Blueprint, request, jsonify

from feature.template_uploader.services.template_service import (
    extract_template_usecase,
    list_templates_usecase,
    get_template_usecase,
    delete_template_usecase,
    autofill_usecase,
)
from api.utils import allowed_file, save_upload_to_temp, cleanup_file


template_bp = Blueprint("template", __name__, url_prefix="/api")

def _get_user_id_from_request(*, source: str) -> str | None:
    """Get user_id from request (frontend should pass Supabase session user.id)."""
    if source == "form":
        return request.form.get("user_id")
    if source == "args":
        return request.args.get("user_id")
    return None


@template_bp.route("/extract/template", methods=["POST"])
def extract_template():
    """
    Extract template structure from a PDF and save to database.
    
    Form Data:
        - file: PDF file (required)
        - user_id: UUID of the user (required)
        - service_line: 'design' or 'inspection' (required)
        - doc_type: Document type, default 'quotation' (optional)
        - template_name: Custom template name (optional)
    
    Returns:
        JSON with created template including fields
    """
    # Validate file
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Only PDF files are allowed"}), 400

    # Get required parameters
    user_id = _get_user_id_from_request(source="form")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400
    
    service_line = request.form.get("service_line")
    if not service_line:
        return jsonify({
            "error": "service_line is required",
            "valid_values": ["design", "inspection"]
        }), 400
    
    # Get optional parameters
    doc_type = request.form.get("doc_type", "quotation")
    template_name = request.form.get("template_name")

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = extract_template_usecase(
            pdf_path=temp_path,
            user_id=user_id,
            service_line=service_line,
            doc_type=doc_type,
            template_name=template_name,
        )
        return jsonify(payload), status
    except Exception as e:
        return jsonify({"error": f"Template extraction failed: {str(e)}"}), 500
    finally:
        cleanup_file(temp_path)


@template_bp.route("/templates", methods=["GET"])
def get_templates():
    """
    List templates for a user with optional filtering.
    
    Query Parameters:
        - user_id: UUID of the user (required)
        - doc_type: Filter by document type (optional)
        - service_line: Filter by service line (optional)
    
    Returns:
        JSON with list of templates
    """
    user_id = _get_user_id_from_request(source="args")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400
    
    doc_type = request.args.get("doc_type")
    service_line = request.args.get("service_line")
    
    payload, status = list_templates_usecase(
        user_id=user_id,
        doc_type=doc_type,
        service_line=service_line,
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
    payload, status = delete_template_usecase(template_id=template_id)
    return jsonify(payload), status


@template_bp.route("/autofill", methods=["POST"])
def autofill_template():
    """
    Extract data from a PDF and fill a template.
    
    Uses taxonomy-based routing to find the appropriate template:
    1. If template_id is provided, uses that specific template
    2. Otherwise, finds a template matching (user_id, service_line, doc_type)
    
    Form Data:
        - file: PDF file to extract data from (required)
        - user_id: UUID of the user (required)
        - service_line: 'design' or 'inspection' (required)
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
        return jsonify({"error": "Only PDF files are allowed"}), 400

    # Get required parameters
    user_id = _get_user_id_from_request(source="form")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400
    
    service_line = request.form.get("service_line")
    if not service_line:
        return jsonify({
            "error": "service_line is required",
            "valid_values": ["design", "inspection"]
        }), 400
    
    # Get optional parameters
    doc_type = request.form.get("doc_type", "quotation")
    template_id = request.form.get("template_id")

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = autofill_usecase(
            pdf_path=temp_path,
            user_id=user_id,
            service_line=service_line,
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
        "valid_service_lines": ["design", "inspection"],
        "valid_doc_types": ["quotation"],
        "valid_field_types": ["text", "date", "currency", "number", "table"],
    }), 200
