from pathlib import Path
from datetime import datetime
from typing import Optional, Tuple, Dict, Any
import os

from dotenv import load_dotenv

from core.constants import VALID_SERVICE_LINES, VALID_DOC_TYPES
from feature.template_uploader.load.repositories.template_repo import TemplateRepository
from feature.template_uploader.load.repositories.repo_client import SupabaseDB
from feature.template_uploader.extract.quote_extractor import extract_quotation
from feature.template_uploader.extract.template_extractor import (
    extract_template_structure,
)
from feature.template_uploader.transform.autofill import autofill_template

load_dotenv()


# *--------------------------------------------------* #
# *----------------- Service Class ----------------* #
# *--------------------------------------------------* #

class TemplateService:
    """
    Orchestrates business logic for Templates.
    Strictly uses DB routing; no heuristic fallbacks.
    """
    
    def __init__(self, repo: TemplateRepository):
        self.repo = repo

    def extract_and_create_template(
        self,
        pdf_path: Path,
        user_id: str,
        service_line: str,
        doc_type: str = "quotation",
        template_name: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], int]:
        """
        Extract structure from PDF and save via Repository.
        """
        if service_line not in VALID_SERVICE_LINES:
            return {"error": f"Invalid service_line. Valid: {VALID_SERVICE_LINES}"}, 400
        
        if doc_type not in VALID_DOC_TYPES:
            return {"error": f"Invalid doc_type. Valid: {VALID_DOC_TYPES}"}, 400
        
        try:
            # 1. Heavy Lifting (Extraction)
            structure = extract_template_structure(pdf_path, doc_type=doc_type)
            
            # 2. Database Operation
            template = self.repo.create_from_structure(
                user_id=user_id,
                structure=structure,
                name=template_name,
                service_line=service_line,
            )
            
            return {"success": True, "template": template}, 200
            
        except FileNotFoundError as e:
            return {"error": f"PDF file not found: {str(e)}"}, 404
        except Exception as e:
            return {"error": f"Template extraction failed: {str(e)}"}, 500

    def list_templates(
        self,
        user_id: str,
        doc_type: Optional[str] = None,
        service_line: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], int]:
        """
        List templates with filtering.
        """
        if doc_type and doc_type not in VALID_DOC_TYPES:
            return {"error": f"Invalid doc_type. Valid: {VALID_DOC_TYPES}"}, 400
        
        if service_line and service_line not in VALID_SERVICE_LINES:
            return {"error": f"Invalid service_line. Valid: {VALID_SERVICE_LINES}"}, 400
        
        try:
            templates = self.repo.get_by_user(
                user_id=user_id,
                doc_type=doc_type,
                service_line=service_line,
            )
            return {"success": True, "templates": templates}, 200
            
        except Exception as e:
            return {"error": f"Failed to list templates: {str(e)}"}, 500

    def get_template(self, template_id: str) -> Tuple[Dict[str, Any], int]:
        """Get single template details."""
        try:
            template = self.repo.get_with_fields(template_id)
            if not template:
                return {"error": "Template not found"}, 404
            return {"success": True, "template": template}, 200
        except Exception as e:
            return {"error": f"Failed to get template: {str(e)}"}, 500

    def delete_template(self, template_id: str) -> Tuple[Dict[str, Any], int]:
        """Delete template."""
        try:
            # Check existence first
            template = self.repo.get(template_id)
            if not template:
                return {"error": "Template not found"}, 404
            
            self.repo.delete(template_id)
            return {"success": True, "message": "Template deleted successfully"}, 200
        except Exception as e:
            return {"error": f"Failed to delete template: {str(e)}"}, 500

    def autofill(
        self,
        pdf_path: Path,
        user_id: str,
        service_line: str,
        doc_type: str = "quotation",
        template_id: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], int]:
        """
        Orchestrate extraction + finding template + filling data.
        """
        if service_line not in VALID_SERVICE_LINES:
            return {"error": f"Invalid service_line. Valid: {VALID_SERVICE_LINES}"}, 400
        if doc_type not in VALID_DOC_TYPES:
            return {"error": f"Invalid doc_type. Valid: {VALID_DOC_TYPES}"}, 400
        
        try:
            # 1. Extract Data from PDF
            extraction_result = extract_quotation(pdf_path)
            extracted_data = extraction_result.get("data", {})
            
            # 2. Find Template (Explicit ID or DB Routing)
            if template_id:
                template = self.repo.get_with_fields(template_id)
                if not template:
                    return {"error": "Template not found"}, 404
            else:
                template = self.repo.find_matching(
                    user_id=user_id,
                    service_line=service_line,
                    doc_type=doc_type,
                )
                
                if not template:
                    return {
                        "error": "No matching template found",
                        "suggestion": "Create a template first.",
                        "routing": {
                            "user_id": user_id,
                            "service_line": service_line,
                            "doc_type": doc_type,
                        }
                    }, 404
            
            # 3. Autofill Logic
            filled_template = autofill_template(template, extracted_data)
            filled_template["filled_at"] = datetime.utcnow().isoformat() + "Z"
            
            return {
                "success": True,
                "template": filled_template,
                "html": filled_template.get("layout_html"),
                "extracted_data": extracted_data,
                "routing": {
                    "user_id": user_id,
                    "service_line": service_line,
                    "doc_type": doc_type,
                    "template_id": template.get("id"),
                }
            }, 200
            
        except FileNotFoundError as e:
            return {"error": f"PDF file not found: {str(e)}"}, 404
        except Exception as e:
            return {"error": f"Autofill failed: {str(e)}"}, 500


# *----------------------------------------------------------------* #
# *-------- Backward Compatibility Use Case Functions --------* #
# *----------------------------------------------------------------* #

def _get_default_service() -> TemplateService:
    """Get a default service instance."""
    schema = os.getenv("TPL_SCHEMA", "user_template_quotation").strip()
    if not schema:
        schema = "user_template_quotation"
    db = SupabaseDB(schema=schema)
    repo = TemplateRepository(db)
    return TemplateService(repo)


def extract_template_usecase(
    pdf_path: Path,
    user_id: str,
    service_line: str,
    doc_type: str = "quotation",
    template_name: Optional[str] = None,
) -> Tuple[Dict, int]:
    return _get_default_service().extract_and_create_template(
        pdf_path, user_id, service_line, doc_type, template_name
    )


def list_templates_usecase(
    user_id: str,
    doc_type: Optional[str] = None,
    service_line: Optional[str] = None,
) -> Tuple[Dict, int]:
    return _get_default_service().list_templates(user_id, doc_type, service_line)


def get_template_usecase(template_id: str) -> Tuple[Dict, int]:
    return _get_default_service().get_template(template_id)


def delete_template_usecase(template_id: str) -> Tuple[Dict, int]:
    return _get_default_service().delete_template(template_id)


def autofill_usecase(
    pdf_path: Path,
    user_id: str,
    service_line: str,
    doc_type: str = "quotation",
    template_id: Optional[str] = None,
) -> Tuple[Dict, int]:
    return _get_default_service().autofill(
        pdf_path, user_id, service_line, doc_type, template_id
    )
