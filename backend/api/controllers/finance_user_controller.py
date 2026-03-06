from flask import Blueprint, request, jsonify

from api.services import finance_user_service
from api.utils import allowed_file, save_upload_to_temp, cleanup_file, is_valid_uuid

finance_user_bp = Blueprint("finance_user", __name__, url_prefix="/api/finance/user")


@finance_user_bp.route("/templates", methods=["GET"])
def get_template_status():
    """Return the current user's template statuses and unlock state."""
    user_id = request.args.get("user_id")
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "valid user_id is required"}), 400

    payload, status = finance_user_service.get_template_status(user_id)
    return jsonify(payload), status


@finance_user_bp.route("/templates/assign-defaults", methods=["POST"])
def assign_defaults():
    """Set any missing template statuses to 'default' and unlock the app."""
    body = request.get_json(silent=True) or {}
    user_id = body.get("user_id")
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "valid user_id is required"}), 400

    payload, status = finance_user_service.assign_defaults(user_id)
    return jsonify(payload), status


@finance_user_bp.route("/templates/upload", methods=["POST"])
def upload_template():
    """Upload a user's own PDF template for a given doc_type."""
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Unsupported file type. Allowed: PDF, PNG, JPEG, GIF, WebP, SVG"}), 400

    user_id = request.form.get("user_id")
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "valid user_id is required"}), 400

    doc_type = request.form.get("doc_type", "").lower()
    if doc_type not in ("quotation", "invoice", "receipt"):
        return jsonify({"error": "doc_type must be one of: quotation, invoice, receipt"}), 400

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = finance_user_service.upload_template(user_id, doc_type, temp_path)
        return jsonify(payload), status
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cleanup_file(temp_path)
