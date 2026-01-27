from flask import Blueprint, request, jsonify

from services.quotation_service import convert_quotation_usecase
from services.template_service import autofill_usecase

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


@quotation_bp.route("/autofill", methods=["POST"])
def autofill():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Only PDF files are allowed"}), 400

    template_id = request.form.get("template_id")
    company_id = request.form.get("company_id", "default")
    doc_type = request.form.get("doc_type", "quotation")

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = autofill_usecase(
            pdf_path=temp_path,
            template_id=template_id,
            company_id=company_id,
            doc_type=doc_type,
        )
        return jsonify(payload), status
    finally:
        cleanup_file(temp_path)

