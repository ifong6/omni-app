from uuid import UUID
from flask import Blueprint, request, jsonify

from database.supabase.repo.finance_user_repo import FinanceUserRepo
from api.utils import allowed_file, save_upload_to_temp, cleanup_file
from shared.constants import VALID_DOC_TYPES

finance_user_bp = Blueprint("finance_user", __name__, url_prefix="/api/finance/user")

_repo = FinanceUserRepo()


def _is_valid_uuid(value: str) -> bool:
    try:
        UUID(value)
        return True
    except (ValueError, TypeError):
        return False


@finance_user_bp.route("/templates", methods=["GET"])
def get_template_status():
    """Return the current user's template statuses and unlock state."""
    user_id = request.args.get("user_id")
    if not user_id or not _is_valid_uuid(user_id):
        return jsonify({"error": "valid user_id is required"}), 400

    row = _repo.get_template_status(user_id)
    if not row:
        return jsonify({"error": "Could not retrieve user record"}), 500

    return jsonify({
        "quotation_template_status": row.get("quotation_template_status", "missing"),
        "invoice_template_status": row.get("invoice_template_status", "missing"),
        "receipt_template_status": row.get("receipt_template_status", "missing"),
        "is_app_unlocked": row.get("is_app_unlocked", False),
    }), 200


@finance_user_bp.route("/templates/assign-defaults", methods=["POST"])
def assign_defaults():
    """Set any missing template statuses to 'default' and unlock the app."""
    body = request.get_json(silent=True) or {}
    user_id = body.get("user_id")
    if not user_id or not _is_valid_uuid(user_id):
        return jsonify({"error": "valid user_id is required"}), 400

    row = _repo.assign_defaults(user_id)
    if not row:
        return jsonify({"error": "Failed to assign defaults"}), 500

    return jsonify({
        "quotation_template_status": row.get("quotation_template_status"),
        "invoice_template_status": row.get("invoice_template_status"),
        "receipt_template_status": row.get("receipt_template_status"),
        "is_app_unlocked": row.get("is_app_unlocked"),
    }), 200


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
    if not user_id or not _is_valid_uuid(user_id):
        return jsonify({"error": "valid user_id is required"}), 400

    doc_type = request.form.get("doc_type", "").lower()
    if doc_type not in ("quotation", "invoice", "receipt"):
        return jsonify({"error": "doc_type must be one of: quotation, invoice, receipt"}), 400

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)

        # TODO: persist the uploaded template file (e.g. via template_engine extract flow)
        # For now, just mark the status as 'uploaded'
        row = _repo.update_template_status(user_id, doc_type, "uploaded")
        return jsonify({
            "message": f"{doc_type} template uploaded",
            "quotation_template_status": row.get("quotation_template_status"),
            "invoice_template_status": row.get("invoice_template_status"),
            "receipt_template_status": row.get("receipt_template_status"),
            "is_app_unlocked": row.get("is_app_unlocked"),
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        cleanup_file(temp_path)
