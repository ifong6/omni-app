from flask import Blueprint, request, jsonify

from services.quotation_service import convert_quotation_usecase
# NOTE: template autofill lives in template_routes.py at POST /api/autofill

from api.utils import allowed_file, save_upload_to_temp, cleanup_file


quotation_bp = Blueprint("quotation", __name__, url_prefix="/api")


@quotation_bp.route("/convert/quotation", methods=["POST"])
def convert_to_quotation():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Only PDF files are allowed"}), 400

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = convert_quotation_usecase(temp_path)
        return jsonify(payload), status
    finally:
        cleanup_file(temp_path)


@quotation_bp.route("/autofill/legacy", methods=["POST"])
def autofill_legacy():
    """
    Legacy autofill endpoint.

    This endpoint is kept only to avoid breaking older clients, but it has been
    renamed to prevent route conflicts with the new template autofill endpoint:
    POST /api/autofill (defined in template_routes.py).

    Prefer using POST /api/autofill with:
    - user_id
    - service_line
    """
    return jsonify(
        {
            "error": "This endpoint is deprecated.",
            "message": "Use POST /api/autofill (template service) instead.",
        }
    ), 410

