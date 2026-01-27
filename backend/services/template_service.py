from pathlib import Path
from datetime import datetime

from core.extraction.quote_extractor import extract_quotation
from core.extraction.template_extractor import (
    extract_template_structure,
    match_template_to_structure,
    autofill_template,
)

from repositories.template_repo import (
    create_template_from_structure,
    get_templates_by_company,
    get_template_with_fields,
    delete_template,
)


def extract_template_usecase(
    pdf_path: Path, doc_type: str, company_id: str, template_name: str | None
):
    try:
        structure = extract_template_structure(pdf_path, doc_type=doc_type)
        template = create_template_from_structure(
            company_id=company_id, structure=structure, name=template_name
        )
        return {"success": True, "template": template}, 200
    except Exception as e:
        return {"error": f"Template extraction failed: {str(e)}"}, 500


def list_templates_usecase(company_id: str, doc_type: str | None):
    templates = get_templates_by_company(company_id, doc_type)
    return {"success": True, "templates": templates}, 200


def get_template_usecase(template_id: str):
    template = get_template_with_fields(template_id)
    if not template:
        return {"error": "Template not found"}, 404
    return {"success": True, "template": template}, 200


def delete_template_usecase(template_id: str):
    try:
        delete_template(template_id)
        return {"success": True}, 200
    except Exception as e:
        return {"error": str(e)}, 500


def autofill_usecase(
    pdf_path: Path, template_id: str | None, company_id: str, doc_type: str
):
    try:
        extraction_result = extract_quotation(pdf_path)
        extracted_data = extraction_result.get("data", {})

        if template_id:
            template = get_template_with_fields(template_id)
            if not template:
                return {"error": "Template not found"}, 404
        else:
            structure = extract_template_structure(pdf_path, doc_type=doc_type)
            existing_templates = get_templates_by_company(company_id, doc_type)
            matched_template = match_template_to_structure(structure, existing_templates)

            if not matched_template:
                return (
                    {
                        "error": "No matching template found",
                        "suggestion": "Create a template first using /api/extract/template",
                    },
                    404,
                )
            template = matched_template

        filled_template = autofill_template(template, extracted_data)
        filled_template["filled_at"] = datetime.utcnow().isoformat() + "Z"

        return (
            {
                "success": True,
                "template": filled_template,
                "html": extraction_result.get("html"),
            },
            200,
        )
    except Exception as e:
        return {"error": f"Autofill failed: {str(e)}"}, 500

