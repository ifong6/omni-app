from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional, Tuple

from flask import Blueprint, request, jsonify, send_file
from shared.constants import DEFAULT_DOC_TYPE, TEMPLATE_STORAGE_DIR, VALID_DOC_TYPES

from feature.template_engine.service import (
    delete_template_usecase,
    autofill_usecase,
)
from api.utils import allowed_file, save_upload_to_temp, cleanup_file, is_valid_uuid

logger = logging.getLogger(__name__)

template_bp = Blueprint("template", __name__, url_prefix="/api")

# ── Two-stage pipeline (detect/refine/complete) moved to feature.batch_upload ──
# Unified endpoints are at /api/upload/*
# See: backend/feature/batch_upload/routes.py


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


# ── POST routes ─────────────────────────────────────────────────


@template_bp.route("/extract/template-v3/confirm-save", methods=["POST"])
def confirm_save_template():
    """
    Save a user-reviewed template to permanent storage.

    Called after the user previews the pipeline output and clicks
    "Save to Library." The JSX and schema are sent from the frontend
    (received earlier from the /complete endpoint).

    JSON Body:
        - jsx: The JSX source code (required)
        - schema: The props schema dict (optional)
        - doc_type: Document type (required)
        - template_name: Filename stem for storage (required)
    """
    import json as _json

    body = request.get_json(silent=True) or {}
    jsx = body.get("jsx")
    schema = body.get("schema")
    doc_type = body.get("doc_type", DEFAULT_DOC_TYPE)
    template_name = body.get("template_name")

    if not jsx or not template_name:
        return jsonify({"error": "jsx and template_name are required"}), 400

    if doc_type not in VALID_DOC_TYPES:
        return jsonify({"error": f"Invalid doc_type: {doc_type}"}), 400

    storage_dir = TEMPLATE_STORAGE_DIR / doc_type
    storage_dir.mkdir(parents=True, exist_ok=True)

    # Write JSX
    jsx_path = storage_dir / f"{template_name}.jsx"
    jsx_path.write_text(jsx, encoding="utf-8")

    # Write schema alongside JSX
    if schema:
        schema_path = storage_dir / f"{template_name}_schema.json"
        schema_path.write_text(
            _json.dumps(schema, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    logger.info(
        "Template saved: %s/%s.jsx (%d bytes)",
        doc_type, template_name, len(jsx),
    )

    return jsonify({
        "success": True,
        "jsx_path": str(jsx_path),
        "doc_type": doc_type,
    }), 201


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
    filename = file.filename or ""

    if not filename:
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(filename):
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
        if temp_path:
            cleanup_file(temp_path)


# ── GET routes ─────────────────────────────────────────────────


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


@template_bp.route("/templates/<path:template_name>/preview", methods=["GET"])
def get_template_preview(template_name: str):
    """
    Return JSX + schema + layout adjustments for a template.

    Provides all data needed to render the preview panel, surviving page refreshes.

    Query Parameters:
        - doc_type: document type folder (default: quotation)

    Returns:
        JSON with jsx, schema, layout_adjustments, doc_type, template_name
    """
    import json as _json

    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    jsx_path = _safe_template_path(doc_type, f"{template_name}.jsx")
    if jsx_path is None:
        return jsonify({"error": "Invalid template name"}), 400
    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    jsx_text = jsx_path.read_text(encoding="utf-8")

    schema = {}
    schema_path = _safe_template_path(doc_type, f"{template_name}_schema.json")
    if schema_path is not None and schema_path.is_file():
        try:
            schema = _json.loads(schema_path.read_text(encoding="utf-8"))
        except Exception:
            logger.warning("Failed to parse schema for %s/%s", doc_type, template_name)

    adjustments = {}
    adj_path = _safe_template_path(doc_type, f"{template_name}.adjustments.json")
    if adj_path is not None and adj_path.is_file():
        try:
            adjustments = _json.loads(adj_path.read_text(encoding="utf-8"))
        except Exception:
            logger.warning("Failed to parse adjustments for %s/%s", doc_type, template_name)

    return jsonify({
        "jsx": jsx_text,
        "schema": schema,
        "layout_adjustments": adjustments,
        "doc_type": doc_type,
        "template_name": template_name,
    })


# ── PUT routes ─────────────────────────────────────────────────


@template_bp.route("/templates/<path:template_name>/layout-adjustments", methods=["PUT"])
def update_layout_adjustments(template_name: str):
    """
    Persist layout adjustments for a template.

    JSON Body:
        - adjustments: dict of {element_id: {dx: number, dy: number}}

    Query Parameters:
        - doc_type: document type folder (default: quotation)
    """
    import json as _json

    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    # Verify the template exists
    jsx_path = _safe_template_path(doc_type, f"{template_name}.jsx")
    if jsx_path is None:
        return jsonify({"error": "Invalid template name"}), 400
    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    body = request.get_json(silent=True) or {}
    adjustments = body.get("adjustments", {})

    adj_path = _safe_template_path(doc_type, f"{template_name}.adjustments.json")
    if adj_path is None:
        return jsonify({"error": "Invalid template name"}), 400

    if not adjustments:
        # Empty adjustments → remove the file
        if adj_path.is_file():
            adj_path.unlink()
    else:
        adj_path.write_text(
            _json.dumps(adjustments, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return jsonify({"success": True})


@template_bp.route("/templates/<path:template_name>/schema-defaults", methods=["PUT"])
def update_schema_defaults(template_name: str):
    """
    Update default values in a template's schema.

    JSON Body:
        - defaults: dict of {field_name: new_default_value}

    Query Parameters:
        - doc_type: document type folder (default: quotation)
    """
    import json as _json

    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    # Verify the template exists
    jsx_path = _safe_template_path(doc_type, f"{template_name}.jsx")
    if jsx_path is None:
        return jsonify({"error": "Invalid template name"}), 400
    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    schema_path = _safe_template_path(doc_type, f"{template_name}_schema.json")
    if schema_path is None or not schema_path.is_file():
        return jsonify({"error": "Schema file not found"}), 404

    body = request.get_json(silent=True) or {}
    new_defaults = body.get("defaults", {})

    if not isinstance(new_defaults, dict):
        return jsonify({"error": "defaults must be an object"}), 400

    try:
        # Load existing schema
        schema = _json.loads(schema_path.read_text(encoding="utf-8"))

        if "properties" not in schema:
            return jsonify({"error": "Invalid schema format"}), 400

        # Update only the default values
        updated_count = 0
        for field_name, new_value in new_defaults.items():
            if field_name in schema["properties"]:
                schema["properties"][field_name]["default"] = new_value
                updated_count += 1

        # Write back to file
        schema_path.write_text(
            _json.dumps(schema, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        logger.info(
            "Updated %d schema defaults for template %s/%s",
            updated_count,
            doc_type,
            template_name,
        )

        return jsonify({
            "success": True,
            "updated_count": updated_count,
        })

    except Exception as e:
        logger.exception("Failed to update schema defaults")
        return jsonify({"error": f"Failed to update schema: {str(e)}"}), 500


# ── DELETE routes ─────────────────────────────────────────────────


@template_bp.route("/templates/<path:template_name>", methods=["DELETE"])
def remove_template(template_name: str):
    """
    Delete a template from storage (both file-based and database).

    Query Parameters:
        - doc_type: document type folder (default: quotation)
        - user_id: UUID of the user (optional for file-based, required for database)
    """
    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    # Try to delete from database first (if template_name is a UUID)
    if is_valid_uuid(template_name):
        try:
            user_id = _get_user_id_from_request(source="args")
            if user_id and is_valid_uuid(user_id):
                # Call the service layer to delete from database + OneDrive
                delete_template_usecase(template_id=template_name)
                return jsonify({"success": True, "source": "database"}), 200
        except Exception as e:
            logger.warning("Database deletion failed for %s, falling back to file: %s", template_name, e)

    # Fallback: delete from local filesystem (legacy file-based templates)
    jsx_path = _safe_template_path(doc_type, f"{template_name}.jsx")
    if jsx_path is None:
        return jsonify({"error": "Invalid template name"}), 400

    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    jsx_path.unlink()

    # Clean up companion files if they exist
    for suffix in ("_schema.json", ".adjustments.json"):
        companion = _safe_template_path(doc_type, f"{template_name}{suffix}")
        if companion is not None and companion.is_file():
            companion.unlink()

    return jsonify({"success": True, "source": "filesystem"}), 200


# ── Field configuration routes ─────────────────────────────────────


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


# ── Job polling routes ─────────────────────────────────────────────


@template_bp.route("/templates/jobs/<job_id>", methods=["GET"])
def get_job_status(job_id: str):
    """Poll job status for V3 pipeline progress."""
    from feature.document_template_parser.services.job_manager import job_manager

    record = job_manager.get_job(job_id)
    if not record:
        return jsonify({"error": f"Job {job_id} not found"}), 404

    return jsonify({
        "job_id": record.job_id,
        "status": record.status.value,
        "current_step": record.current_step,
        "error": record.error,
    }), 200


@template_bp.route("/templates/jobs/<job_id>/result", methods=["GET"])
def get_job_result(job_id: str):
    """Fetch final JSX + schema after pipeline completes."""
    from feature.document_template_parser.services.job_manager import job_manager

    record = job_manager.get_job(job_id)
    if not record:
        return jsonify({"error": f"Job {job_id} not found"}), 404

    if record.status.value not in ("completed", "failed"):
        return jsonify({"error": f"Job still {record.status.value}"}), 202

    return jsonify({
        "job_id": record.job_id,
        "status": record.status.value,
        "jsx": record.result_jsx,
        "schema": record.result_schema,
        "doc_type": record.doc_type,
        "error": record.error,
    }), 200


# ── Dev: E2E test artifact preview ──────────────────────────────

_E2E_DIR = Path(__file__).resolve().parents[3] / "tests" / "template_v3" / "E2E_test"

_E2E_STEP_FILES = {
    "7":   ("7_templatize",     "template.jsx",  "props_schema.json"),
    "8":   ("8_final_output",   "template.jsx",  "props_schema.json"),
}


@template_bp.route("/dev/e2e-steps", methods=["GET"])
def dev_e2e_steps():
    """List available E2E test steps with their artifacts."""
    import json as _json

    steps = []
    for key, (folder, jsx_file, schema_file) in _E2E_STEP_FILES.items():
        d = _E2E_DIR / folder
        jsx_path = d / jsx_file
        schema_path = d / schema_file
        steps.append({
            "step": key,
            "folder": folder,
            "has_jsx": jsx_path.exists(),
            "has_schema": schema_path.exists(),
            "jsx_size": jsx_path.stat().st_size if jsx_path.exists() else 0,
        })

    # Also include reference image info
    ref_png = _E2E_DIR / "0_preprocess" / "reference.png"

    return jsonify({
        "steps": steps,
        "has_reference": ref_png.exists(),
        "e2e_dir": str(_E2E_DIR),
    })


@template_bp.route("/dev/e2e-jsx/<step>", methods=["GET"])
def dev_e2e_jsx(step: str):
    """Serve JSX from an E2E test step folder."""
    if step not in _E2E_STEP_FILES:
        return jsonify({"error": f"Unknown step '{step}'. Valid: {list(_E2E_STEP_FILES.keys())}"}), 404

    folder, jsx_file, _ = _E2E_STEP_FILES[step]
    jsx_path = _E2E_DIR / folder / jsx_file

    if not jsx_path.exists():
        return jsonify({"error": f"No JSX found at {jsx_path}"}), 404

    return jsx_path.read_text(encoding="utf-8"), 200, {"Content-Type": "text/plain; charset=utf-8"}


@template_bp.route("/dev/e2e-schema/<step>", methods=["GET"])
def dev_e2e_schema(step: str):
    """Serve props_schema.json from an E2E test step folder."""
    import json as _json

    if step not in _E2E_STEP_FILES:
        return jsonify({"error": f"Unknown step '{step}'"}), 404

    folder, _, schema_file = _E2E_STEP_FILES[step]
    schema_path = _E2E_DIR / folder / schema_file

    if not schema_path.exists():
        return jsonify({"error": f"No schema found at {schema_path}"}), 404

    return jsonify(_json.loads(schema_path.read_text(encoding="utf-8")))


@template_bp.route("/dev/e2e-reference", methods=["GET"])
def dev_e2e_reference():
    """Serve the reference PNG from E2E test preprocessing."""
    ref_png = _E2E_DIR / "0_preprocess" / "reference.png"
    if not ref_png.exists():
        return jsonify({"error": "No reference image found"}), 404
    return send_file(str(ref_png), mimetype="image/png")
