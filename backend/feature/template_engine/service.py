"""
Template Engine Service

Orchestrates the template processing pipeline (Extract → Transform → Load)
by delegating to specialized components.
"""
from typing import Optional, Tuple, Dict, Any, List
from pathlib import Path
from datetime import datetime
import logging
import re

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
from feature.template_engine.validation.validation_service import ValidationService
from shared.constants import DEFAULT_DOC_TYPE

from shared.supabase_storage import upload_template_html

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

    def create_template_from_pdf(
        self,
        pdf_path: Path,
        user_id: str,
        doc_type: str = DEFAULT_DOC_TYPE,
        template_name: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], int]:
        """
        Orchestrates the template creation workflow following the E-T-L pattern:
            1. Validates inputs.
            2. Extract: Extracts structure from PDF using the IPDFParser.
            3. Transform: Optimizes HTML and maps data.
            4. Validate: Runs comprehensive validation on structure before load.
            5. Load: Persists the new template definition.
        """
        try:
            # 1. Extract - Get raw structure from PDF (pass doc_type for tailored prompt)
            raw_structure = self.pdf_parser.analyze_pdf_vision(pdf_path, doc_type=doc_type)
            raw_html = raw_structure.get("layout_html", "")
            raw_fields = raw_structure.get("fields", [])

            # Use the doc_type detected by the extractor (keyword-based classification
            # on the PDF heading).  The caller's value is only a fallback.
            detected_doc_type = raw_structure.get("doc_type", doc_type)
            logger.info(f"Using detected doc_type: {detected_doc_type} (caller passed: {doc_type})")
            doc_type = detected_doc_type

            # Validate the detected doc_type
            validation_error, status = self.validation_service.validate_doc_type(doc_type)
            if validation_error:
                return validation_error, status

            # 2. Transform - Optimize HTML
            optimized_html = self.html_transformer.optimize_to_grid(raw_html)

            # 2b. Templatize — strip variable data (customer values, line-item
            #     content, amounts) so the saved template is a blank skeleton.
            optimized_html = self.html_transformer.templatize_html(optimized_html)

            # If extractor returned no fields, derive from HTML
            if not raw_fields and hasattr(self.html_transformer, "extract_fields_from_html"):
                raw_fields = self.html_transformer.extract_fields_from_html(optimized_html)
            validated_fields = self.html_transformer.map_to_pydantic(raw_fields)

            # Logo Injection — temporarily disabled for pitching / generic demos.
            # logo_data_uri = raw_structure.get("logo_data_uri")
            # if logo_data_uri and hasattr(self.html_transformer, "inject_logo"):
            #     optimized_html = self.html_transformer.inject_logo(optimized_html, logo_data_uri)
            #     logger.info("Company logo injected into template HTML.")

            # 3. Validate - Comprehensive validation before persisting
            validation_error, status = self.validation_service.validate_template_structure(
                layout_html=optimized_html,
                fields=validated_fields,
                doc_type=doc_type
            )
            if validation_error:
                return validation_error, status

            # 4. Load - Persist template definition first to get template_id, then upload HTML to storage
            # Save template without HTML (we'll add the path after upload)
            template_id = self.template_repo.save_template_definition(
                user_id=user_id,
                html="",  # Not stored in DB anymore
                fields=validated_fields,
                name=template_name,
                doc_type=doc_type,
                layout_html_path=None,  # Will be set after upload
            )

            # Upload HTML to Supabase Storage (required)
            try:
                object_path = upload_template_html(
                    user_id=user_id,
                    template_id=template_id,
                    html=optimized_html,
                )
                # Update template with storage path
                self.template_repo.update(template_id, layout_html_path=object_path)
            except Exception as e:
                logger.error(f"Failed to upload template HTML to storage: {e}")
                # Template is created but without HTML - this is a critical error
                # You may want to delete the template or mark it as incomplete
                raise RuntimeError(f"Template created but HTML upload failed: {e}") from e

            # 5. Return - Fetch and return the created template
            new_template = self.template_repo.fetch_template(template_id)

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
                doc_type=template.get("doc_type", DEFAULT_DOC_TYPE)
            )
            if validation_error:
                return validation_error, status

            # 2. Extract Data using AutofillStrategy (LlamaCloud Extraction API)
            schema = template.get("fields", [])
            if not schema:
                return {"error": "Template has no fields (schema) to extract against."}, 400

            strategy = AutofillStrategy(self.pdf_parser)
            extracted_data = strategy.extract(pdf_path, schema=schema)

            # 2b. Second pass cleanup - strip and normalize customer name and address
            extracted_data = self._cleanup_extracted_data(extracted_data)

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

    def _cleanup_extracted_data(self, extracted_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Second pass cleanup: strip and normalize extracted values, especially
        customer name and address fields.
        
        This addresses common extraction issues:
        - Extra whitespace/newlines
        - Inconsistent formatting
        - Partial or merged field values
        """
        cleaned = {}
        
        for key, value in extracted_data.items():
            if value is None:
                cleaned[key] = None
                continue
                
            # Handle string values
            if isinstance(value, str):
                cleaned_value = value.strip()
                # Normalize whitespace (multiple spaces/newlines -> single space)
                cleaned_value = ' '.join(cleaned_value.split())
                
                # Special handling for customer name and address fields
                if 'customer_name' in key.lower() or 'client_name' in key.lower():
                    # Remove common prefixes/suffixes that might get extracted
                    cleaned_value = cleaned_value.replace('Customer Name:', '').replace('客戶名稱:', '')
                    cleaned_value = cleaned_value.replace('Client Name:', '').replace('客戶:', '')
                    cleaned_value = cleaned_value.strip()
                
                elif 'address' in key.lower():
                    # Normalize address formatting (remove extra commas, normalize line breaks)
                    cleaned_value = cleaned_value.replace('\n', ', ').replace('\r', '')
                    # Remove duplicate commas
                    cleaned_value = re.sub(r',\s*,', ',', cleaned_value)
                    cleaned_value = cleaned_value.strip(', ')
                
                cleaned[key] = cleaned_value if cleaned_value else None
                
            # Handle lists (e.g., line_items)
            elif isinstance(value, list):
                cleaned[key] = value  # Keep lists as-is for now
                
            # Handle dicts
            elif isinstance(value, dict):
                cleaned[key] = value  # Keep dicts as-is for now
                
            # Handle other types (numbers, etc.)
            else:
                cleaned[key] = value
                
        return cleaned


# ─────────────────────────────────────────────────────────────────────────────
# Use-case functions (thin wrappers for route handlers)
# ─────────────────────────────────────────────────────────────────────────────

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
    doc_type: str = DEFAULT_DOC_TYPE,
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
    doc_type: str = DEFAULT_DOC_TYPE,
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
