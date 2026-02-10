from typing import Optional, Tuple, Dict, Any, List
from pathlib import Path
from datetime import datetime
import logging, json

from feature.template_engine.interfaces.base_interfaces import (
    IPDFParser,
    IHTMLTransformer,
    ITemplateRepository,
    IDocumentHydrator,
)
from feature.template_engine.extract.llama_pdf_extractor import LlamaPDFParser
from feature.template_engine.extract.strategies import AutofillStrategy
from feature.template_engine.transform.html_postprocess import HTMLPostprocessor
from feature.template_engine.load.template_hydrator import TemplateHydrator
from feature.template_engine.load.repositories.template_repo import _get_default_repo
from feature.template_engine.load.repositories.exceptions import (
    TemplateRepositoryError,
    ValidationError,
)
from feature.template_engine.models.template_models import FormField
from feature.template_engine.core.validation_service import ValidationService

logger = logging.getLogger(__name__)

class TemplateService:
    """
    TemplateService orchestrates the template processing pipeline by delegating
    to specialized components for extraction, transformation, and loading.
    """

    def __init__(
        self,
        pdf_parser: IPDFParser,
        html_transformer: IHTMLTransformer,
        template_repo: ITemplateRepository,
        document_hydrator: IDocumentHydrator,
        validation_service: ValidationService,
    ):
        self.pdf_parser = pdf_parser
        self.html_transformer = html_transformer
        self.template_repo = template_repo
        self.document_hydrator = document_hydrator
        self.validation_service = validation_service

    def _log_debug(self, location: str, message: str, data: Dict[str, Any]):
        """Helper to maintain your specific debug logging format."""
        try:
            with open('/Users/keven/Desktop/omni-app/.cursor/debug.log', 'a') as f:
                log_entry = {
                    "sessionId": "debug-session",
                    "runId": "run1",
                    "hypothesisId": "C",
                    "location": location,
                    "message": message,
                    "data": data
                }
                f.write(json.dumps(log_entry) + '\n')
        except Exception as e:
            logger.error(f"Failed to write to debug log: {e}")

    def create_template_from_pdf(
        self,
        pdf_path: Path,
        user_id: str,
        doc_type: str = "quotation",
        template_name: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], int]:
        
        self._log_debug("TemplateService.py:create_template_from_pdf:entry", "create_template_from_pdf called", {
            "pdf_path": str(pdf_path), "user_id": user_id, "doc_type": doc_type, "template_name": template_name
        })

        # Input Validation
        validation_error, status = self.validation_service.validate_doc_type(doc_type)
        if validation_error:
            return validation_error, status

        try:
            self._log_debug("TemplateService.py:create_template_from_pdf:pdf_path_before_analyze", "PDF path before analyze_pdf_vision", {
                "pdf_path": str(pdf_path)
            })

            # 1. Phase 1: Extract - Get raw structure from PDF per ETL plan
            raw_structure = self.pdf_parser.analyze_pdf_vision(pdf_path)
            raw_html = raw_structure.get("layout_html", "")
            raw_fields = raw_structure.get("fields", [])

            self._log_debug("TemplateService.py:create_template_from_pdf:raw_html_before_optimize", "Raw HTML before optimize_to_grid", {
                "raw_html_length": len(raw_html)
            })

            # 2. Phase 2: Transform - Optimize HTML (Now high-fidelity ready)
            optimized_html = self.html_transformer.optimize_to_grid(raw_html)
            # If extractor returned no fields (e.g. LlamaPDFParser returns []), derive from HTML
            if not raw_fields and hasattr(self.html_transformer, "extract_fields_from_html"):
                raw_fields = self.html_transformer.extract_fields_from_html(optimized_html)
            validated_fields = self.html_transformer.map_to_pydantic(raw_fields)

            # Phase 2b: Logo Injection — temporarily disabled for pitching / generic demos.
            # Keeping this block commented makes it easy to re‑enable later without code changes.
            # logo_data_uri = raw_structure.get("logo_data_uri")
            # if logo_data_uri and hasattr(self.html_transformer, "inject_logo"):
            #     optimized_html = self.html_transformer.inject_logo(optimized_html, logo_data_uri)
            #     logger.info("Company logo injected into template HTML.")

            # 3. Phase 3: Validate - Comprehensive validation before persisting 
            validation_error, status = self.validation_service.validate_template_structure(
                layout_html=optimized_html,
                fields=validated_fields,
                doc_type=doc_type
            )
            if validation_error:
                return validation_error, status

            self._log_debug("TemplateService.py:create_template_from_pdf:before_save_template_definition", "Before saving template definition", {
                "user_id": user_id, "optimized_html_length": len(optimized_html), "validated_fields_count": len(validated_fields)
            })

            # 4. Phase 4: Load - Persist the template definition
            template_id = self.template_repo.save_template_definition(
                user_id=user_id,
                html=optimized_html,
                fields=validated_fields,
                name=template_name,
                doc_type=doc_type,
            )

            # 5. Return - Fetch and return the created template
            new_template = self.template_repo.fetch_template(template_id)

            self._log_debug("TemplateService.py:create_template_from_pdf:exit", "create_template_from_pdf returning", {
                "new_template_id": new_template.get("id"), "success": True
            })
            
            return {"success": True, "template": new_template}, 201

        except FileNotFoundError as e:
            logger.error(f"PDF not found for template creation: {e}")
            return {"error": f"PDF file not found: {pdf_path}"}, 404
        except Exception as e:
            logger.exception("Template extraction and creation failed.")
            return {"error": f"An unexpected error occurred: {str(e)}"}, 500

    def autofill_existing_template(
        self,
        pdf_path: Path,
        template_id: str,
        user_id: str,
    ) -> Tuple[Dict[str, Any], int]:
        """
        Orchestrates the document autofill workflow using extraction strategies
        and the document hydrator.
        """
        try:
            # 1. Fetch and validate Template structure
            template = self.template_repo.fetch_template(template_id)
            if not template:
                return {"error": f"Template with id {template_id} not found"}, 404

            # Authorization check
            if template.get('user_id') != user_id:
                return {"error": "You do not have permission to use this template"}, 403

            # Validate existing template structure
            validation_error, status = self.validation_service.validate_template_structure(
                layout_html=template.get("layout_html", ""),
                fields=template.get("fields", []),
                doc_type=template.get("doc_type", "quotation")
            )
            if validation_error:
                return validation_error, status

            # 2. Extract Data using AutofillStrategy (LlamaCloud Extraction API)
            schema = template.get("fields", [])
            if not schema:
                return {"error": "Template has no fields (schema) to extract against."}, 400

            strategy = AutofillStrategy(self.pdf_parser)
            extracted_data = strategy.extract(pdf_path, schema=schema)

            # 3. Transform extracted data for Hydrator
            hydrator_data = {"fields": []}
            for field_key, field_value in extracted_data.items():
                matching_schema_field = next(
                    (f for f in schema if f.get("key") == field_key), None
                )
                if matching_schema_field:
                    hydrator_data["fields"].append({
                        "key": field_key,
                        "value": field_value,
                        "label": matching_schema_field.get("label"),
                        "field_type": matching_schema_field.get("field_type"),
                    })

            # 4. Hydrate HTML (Inject extracted data into the skeleton)
            html_skeleton = template.get("layout_html", "")
            filled_html = self.document_hydrator.inject_data(html_skeleton, hydrator_data)

            # Add metadata for return
            template["layout_html"] = filled_html
            template["filled_at"] = datetime.utcnow().isoformat() + "Z"

            return {
                "success": True,
                "template": template,
                "html": filled_html,
                "extracted_data": extracted_data,
            }, 200

        except FileNotFoundError as e:
            logger.error(f"PDF not found for autofill: {e}")
            return {"error": f"PDF file not found: {pdf_path}"}, 404
        except ValueError as e:
            logger.warning(f"Autofill precondition failed: {e}")
            return {"error": f"Invalid request for autofill: {str(e)}"}, 400
        except Exception as e:
            logger.exception("Autofill process failed.")
            return {"error": f"An unexpected error occurred: {str(e)}"}, 500


def _get_template_service(
    template_repo: Optional[ITemplateRepository] = None,
) -> TemplateService:
    return TemplateService(
        pdf_parser=LlamaPDFParser(),
        html_transformer=HTMLPostprocessor(),
        template_repo=template_repo or _get_default_repo(),
        document_hydrator=TemplateHydrator(),
        validation_service=ValidationService(),
    )


def extract_template_usecase(
    pdf_path: Path,
    user_id: str,
    doc_type: str = "quotation",
    template_name: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    service = _get_template_service()
    return service.create_template_from_pdf(
        pdf_path=pdf_path,
        user_id=user_id,
        doc_type=doc_type,
        template_name=template_name,
    )


def list_templates_usecase(
    user_id: str,
    doc_type: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    try:
        templates = _get_default_repo().get_by_user(user_id=user_id, doc_type=doc_type)
        return {"templates": templates}, 200
    except ValidationError as exc:
        return {"error": str(exc)}, 400
    except TemplateRepositoryError as exc:
        logger.exception("Failed to list templates.")
        return {"error": str(exc)}, 500
    except Exception as exc:
        logger.exception("Failed to list templates.")
        return {"error": f"An unexpected error occurred: {str(exc)}"}, 500


def get_template_usecase(template_id: str) -> Tuple[Dict[str, Any], int]:
    try:
        template = _get_default_repo().get_with_fields(template_id)
        if not template:
            return {"error": f"Template with id {template_id} not found"}, 404
        return {"template": template}, 200
    except TemplateRepositoryError as exc:
        logger.exception("Failed to get template.")
        return {"error": str(exc)}, 500
    except Exception as exc:
        logger.exception("Failed to get template.")
        return {"error": f"An unexpected error occurred: {str(exc)}"}, 500


def delete_template_usecase(template_id: str) -> Tuple[Dict[str, Any], int]:
    try:
        repo = _get_default_repo()
        template = repo.get(template_id)
        if not template:
            return {"error": f"Template with id {template_id} not found"}, 404
        repo.delete(template_id)
        return {"success": True}, 200
    except TemplateRepositoryError as exc:
        logger.exception("Failed to delete template.")
        return {"error": str(exc)}, 500
    except Exception as exc:
        logger.exception("Failed to delete template.")
        return {"error": f"An unexpected error occurred: {str(exc)}"}, 500


def autofill_usecase(
    pdf_path: Path,
    user_id: str,
    doc_type: str = "quotation",
    template_id: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    try:
        repo = _get_default_repo()
        resolved_template_id = template_id

        if template_id:
            template = repo.get_with_fields(template_id)
            if not template:
                return {"error": f"Template with id {template_id} not found"}, 404
            if template.get("user_id") != user_id:
                return {"error": "You do not have permission to use this template"}, 403
        else:
            template = repo.find_matching(user_id=user_id, doc_type=doc_type)
            if not template:
                return {"error": "No matching template found"}, 404
            resolved_template_id = template.get("id")

        service = _get_template_service(template_repo=repo)
        return service.autofill_existing_template(
            pdf_path=pdf_path,
            template_id=resolved_template_id,
            user_id=user_id,
        )
    except ValidationError as exc:
        return {"error": str(exc)}, 400
    except TemplateRepositoryError as exc:
        logger.exception("Failed to autofill template.")
        return {"error": str(exc)}, 500
    except Exception as exc:
        logger.exception("Failed to autofill template.")
        return {"error": f"An unexpected error occurred: {str(exc)}"}, 500
