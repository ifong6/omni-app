from flask import Blueprint, request, jsonify

from services.template_service import (
    extract_template_usecase,
    list_templates_usecase,
    get_template_usecase,
    delete_template_usecase,
)
from api.utils import allowed_file, save_upload_to_temp, cleanup_file


template_bp = Blueprint("template", __name__, url_prefix="/api")


@template_bp.route("/extract/template", methods=["POST"])
def extract_template():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Only PDF files are allowed"}), 400

    doc_type = request.form.get("doc_type", "quotation")
    company_id = request.form.get("company_id", "default")
    template_name = request.form.get("template_name")  # optional

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = extract_template_usecase(
            pdf_path=temp_path,
            doc_type=doc_type,
            company_id=company_id,
            template_name=template_name,
        )
        return jsonify(payload), status
    finally:
        cleanup_file(temp_path)


@template_bp.route("/templates", methods=["GET"])
def get_templates():
    company_id = request.args.get("company_id", "default")
    doc_type = request.args.get("doc_type")  # optional filter
    payload, status = list_templates_usecase(company_id=company_id, doc_type=doc_type)
    return jsonify(payload), status


@template_bp.route("/templates/<template_id>", methods=["GET"])
def get_template(template_id: str):
    payload, status = get_template_usecase(template_id=template_id)
    return jsonify(payload), status


@template_bp.route("/templates/<template_id>", methods=["DELETE"])
def remove_template(template_id: str):
    payload, status = delete_template_usecase(template_id=template_id)
    return jsonify(payload), status

