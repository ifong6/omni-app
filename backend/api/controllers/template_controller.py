import os
from pathlib import Path
from typing import Optional, Tuple
from flask import Blueprint, request, jsonify, send_file
from shared.constants import DEFAULT_DOC_TYPE, TEMPLATE_STORAGE_DIR

from feature.template_engine.debug_loggers.extract_debug_helpers import log_extract_debug

from feature.template_engine.service import (
    extract_template_usecase,
    list_templates_usecase,
    get_template_usecase,
    delete_template_usecase,
    autofill_usecase,
)
from api.services.template_parser_v3_service import extract_template_v3
from feature.template_filler_service import fill_template
from shared.constants import VALID_DOC_TYPES
from api.utils import allowed_file, save_upload_to_temp, cleanup_file, is_valid_uuid


template_bp = Blueprint("template", __name__, url_prefix="/api")


def _get_user_id_from_request(*, source: str) -> Optional[str]:
    """Get user_id from request (frontend should pass Supabase session user.id)."""
    if source == "form":
        return request.form.get("user_id")
    if source == "args":
        return request.args.get("user_id")
    if source == "json":
        body = request.get_json(silent=True) or {}
        return body.get("user_id")
    return None


def _validate_doc_type(doc_type: str) -> Optional[Tuple]:
    """Return a (response, status) tuple if doc_type is invalid, else None."""
    if doc_type not in VALID_DOC_TYPES:
        return jsonify({"error": f"Invalid doc_type: {doc_type}"}), 400
    return None


def _safe_template_path(doc_type: str, filename: str) -> Optional[Path]:
    """Build a path under TEMPLATE_STORAGE_DIR and verify it doesn't escape.

    Returns the resolved Path, or None if the path would escape the storage dir.
    """
    constructed = (TEMPLATE_STORAGE_DIR / doc_type / filename).resolve()
    if not constructed.is_relative_to(TEMPLATE_STORAGE_DIR.resolve()):
        return None
    return constructed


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
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "A valid user_id (UUID) is required"}), 400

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
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "A valid user_id (UUID) is required"}), 400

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
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "A valid user_id (UUID) is required"}), 400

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
    err = _validate_doc_type(doc_type)
    if err:
        return err
    storage_dir = TEMPLATE_STORAGE_DIR / doc_type

    templates = []
    if storage_dir.is_dir():
        for f in sorted(storage_dir.iterdir()):
            if f.suffix == ".jsx" and f.is_file():
                templates.append({
                    "id": f.stem,
                    "name": f.stem,
                    "doc_type": doc_type,
                    "jsx_path": f.name,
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
    err = _validate_doc_type(doc_type)
    if err:
        return err

    jsx_path = _safe_template_path(doc_type, f"{template_name}.jsx")
    if jsx_path is None:
        return jsonify({"error": "Invalid template name"}), 400

    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    return send_file(jsx_path, mimetype="text/jsx; charset=utf-8")


@template_bp.route("/templates/<path:template_name>/schema", methods=["GET"])
def get_template_schema(template_name: str):
    """
    Serve the props_schema.json for a template.

    Query Parameters:
        - doc_type: document type folder (default: quotation)
    """
    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    schema_path = _safe_template_path(doc_type, f"{template_name}.schema.json")
    if schema_path is None:
        return jsonify({"error": "Invalid template name"}), 400

    if not schema_path.is_file():
        return jsonify({"error": f"Schema not found: {template_name}"}), 404

    return send_file(schema_path, mimetype="application/json; charset=utf-8")


@template_bp.route("/templates/<path:template_name>/fill", methods=["POST"])
def fill_template_route(template_name: str):
    """
    Fill a template's props with data (e.g. from finance agent output).

    Query Parameters:
        - doc_type: document type folder (default: quotation)

    JSON Body:
        - data: dict of fields to fill into the template

    Returns:
        { "filled_props": {...}, "jsx_code": "...", "schema_used": bool }
    """
    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    # Path traversal check on template_name
    safe = _safe_template_path(doc_type, f"{template_name}.jsx")
    if safe is None:
        return jsonify({"error": "Invalid template name"}), 400

    body = request.get_json(silent=True) or {}
    data = body.get("data")

    if not data or not isinstance(data, dict):
        return jsonify({"error": "Request body must contain a 'data' object"}), 400

    result = fill_template(template_name, doc_type, data)

    if "error" in result:
        return jsonify(result), 404

    return jsonify(result), 200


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
        - user_id: UUID of the user (required)
    """
    user_id = _get_user_id_from_request(source="args")
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "A valid user_id (UUID) is required"}), 400

    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    jsx_path = _safe_template_path(doc_type, f"{template_name}.jsx")
    if jsx_path is None:
        return jsonify({"error": "Invalid template name"}), 400

    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    jsx_path.unlink()

    # Clean up companion schema file if it exists
    schema_path = _safe_template_path(doc_type, f"{template_name}.schema.json")
    if schema_path is not None and schema_path.is_file():
        schema_path.unlink()

    return jsonify({"success": True}), 200


# ── Activation stubs (future: persist to DB) ──────────────────────────

@template_bp.route("/templates/activate", methods=["POST"])
def activate_template():
    """
    Stub: Set the active template for a (user_id, doc_type) pair.

    JSON Body:
        - user_id: UUID of the user (required)
        - doc_type: Document type (required)
        - template_id: Template name to activate (required)

    Future: persists choice to DB. POC: returns 200 acknowledgement.
    """
    body = request.get_json(silent=True) or {}
    user_id = body.get("user_id")
    doc_type = body.get("doc_type")
    template_id = body.get("template_id")

    if not all([user_id, doc_type, template_id]):
        return jsonify({"error": "user_id, doc_type, and template_id are required"}), 400

    if not is_valid_uuid(user_id):
        return jsonify({"error": "A valid user_id (UUID) is required"}), 400

    err = _validate_doc_type(doc_type)
    if err:
        return err

    # POC: validate template exists on disk (with path traversal check)
    jsx_path = _safe_template_path(doc_type, f"{template_id}.jsx")
    if jsx_path is None:
        return jsonify({"error": "Invalid template_id"}), 400

    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_id}"}), 404

    # TODO: persist (user_id, doc_type, template_id) to DB
    return jsonify({
        "activated": True,
        "user_id": user_id,
        "doc_type": doc_type,
        "template_id": template_id,
    }), 200


@template_bp.route("/templates/<doc_type>/fields", methods=["GET"])
def get_template_fields(doc_type: str):
    """
    Return all fields from the template schema with their source & rules config.

    Used by the frontend Template Field Configuration UI.
    """
    from api.services.template_field_config_service import get_field_config

    if doc_type not in VALID_DOC_TYPES:
        return jsonify({"error": f"Invalid doc_type: {doc_type}"}), 400

    payload, status = get_field_config(doc_type)
    return jsonify(payload), status


@template_bp.route("/templates/<doc_type>/fields", methods=["PUT"])
def update_template_fields(doc_type: str):
    """
    Update source & rules config for template fields.

    JSON Body:
        {
          "fields": {
            "customer_name": { "source": "user" },
            "date": { "source": "backend" },
            ...
          }
        }
    """
    from api.services.template_field_config_service import update_field_config

    if doc_type not in VALID_DOC_TYPES:
        return jsonify({"error": f"Invalid doc_type: {doc_type}"}), 400

    body = request.get_json(silent=True) or {}
    fields = body.get("fields")

    if not fields or not isinstance(fields, dict):
        return jsonify({"error": "Request body must contain a 'fields' object"}), 400

    payload, status = update_field_config(doc_type, fields)
    return jsonify(payload), status


@template_bp.route("/templates/active", methods=["GET"])
def get_active_templates():
    """
    Stub: List available templates per doc_type from template_storage/.

    Query Parameters:
        - user_id: UUID of the user (required for future DB lookup)

    Future: returns the user's activated template per doc_type.
    POC: scans template_storage/ and returns whatever exists.
    """
    result = {}
    if TEMPLATE_STORAGE_DIR.is_dir():
        for doc_dir in sorted(TEMPLATE_STORAGE_DIR.iterdir()):
            if not doc_dir.is_dir():
                continue
            schemas = sorted(doc_dir.glob("*.schema.json"))
            if schemas:
                template_id = schemas[0].stem.replace(".schema", "")
                result[doc_dir.name] = {
                    "template_id": template_id,
                    "has_schema": True,
                }

    return jsonify({"active_templates": result}), 200
