import os
from pathlib import Path
from typing import Optional
from flask import Blueprint, request, jsonify, send_file
from shared.constants import DEFAULT_DOC_TYPE

TEMPLATE_STORAGE_DIR = Path(__file__).resolve().parent.parent.parent.parent / "template_storage"

from feature.template_engine.debug_loggers.extract_debug_helpers import log_extract_debug

from feature.template_engine.service import (
    extract_template_usecase,
    list_templates_usecase,
    get_template_usecase,
    delete_template_usecase,
    autofill_usecase,
)
from api.services.template_parser_v3_service import extract_template_v3
from shared.constants import VALID_DOC_TYPES
from api.utils import allowed_file, save_upload_to_temp, cleanup_file, is_valid_uuid


template_bp = Blueprint("template", __name__, url_prefix="/api")

def _get_user_id_from_request(*, source: str) -> Optional[str]:
    """Get user_id from request (frontend should pass Supabase session user.id)."""
    if source == "form":
        return request.form.get("user_id")
    if source == "args":
        return request.args.get("user_id")
    return None


# POST routes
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


@template_bp.route("/extract/template-v3", methods=["POST"])
def extract_template_v3_route():
    """
    Extract template using V3 pipeline (pipeline.py).

    Form Data:
        - file: PDF file (required)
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
        payload, status = extract_template_v3(
            pdf_path=temp_path,
            user_id=user_id,
            doc_type=doc_type,
            template_name=template_name,
            original_name=file.filename,
        )
        return jsonify(payload), status
    except Exception as e:
        return jsonify({"error": f"An unexpected error occurred: {str(e)}"}), 500
    finally:
        cleanup_file(temp_path)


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


# GET routes
@template_bp.route("/templates", methods=["GET"])
def get_templates():
    """
    List .jsx templates from local template_storage/.

    Query Parameters:
        - doc_type: Filter by document type (default: quotation)
    """
    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    storage_dir = TEMPLATE_STORAGE_DIR / doc_type

    templates = []
    if storage_dir.is_dir():
        for f in sorted(storage_dir.iterdir()):
            if f.suffix == ".jsx" and f.is_file():
                templates.append({
                    "id": f.stem,
                    "name": f.stem,
                    "doc_type": doc_type,
                    "jsx_path": str(f),
                    "size": f.stat().st_size,
                })

    return jsonify({"templates": templates}), 200


@template_bp.route("/templates/<path:template_name>/jsx", methods=["GET"])
def get_template_jsx(template_name: str):
    """
    Serve a single .jsx template file content.

    Query Parameters:
        - doc_type: document type folder (default: quotation)
    """
    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    jsx_path = TEMPLATE_STORAGE_DIR / doc_type / f"{template_name}.jsx"

    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    return send_file(jsx_path, mimetype="text/jsx; charset=utf-8")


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


# DELETE routes
@template_bp.route("/templates/<path:template_name>", methods=["DELETE"])
def remove_template(template_name: str):
    """
    Delete a .jsx template from local storage.

    Query Parameters:
        - doc_type: document type folder (default: quotation)
    """
    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    jsx_path = TEMPLATE_STORAGE_DIR / doc_type / f"{template_name}.jsx"

    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    jsx_path.unlink()
    return jsonify({"success": True}), 200
