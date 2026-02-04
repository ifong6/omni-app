from typing import Optional, Tuple, Dict, Any, List
from pathlib import Path
from datetime import datetime
import logging

from backend.feature.template_engine.interfaces.base_interfaces import (
    IPDFExtractor,
    ITemplateRepository,
    IDocumentHydrator,
)
from backend.feature.template_engine.models.template_models import FormField
from .validation_service import ValidationService
from backend.feature.template_engine.extract.llama_pdf_extractor import LlamaPDFExtractor

logger = logging.getLogger(__name__)

class TemplateService:
    """
    TemplateService orchestrates the template processing pipeline by delegating
    to specialized components for extraction, transformation, and loading.
    """

    def __init__(
        self,
        pdf_extractor: IPDFExtractor,
        template_repo: ITemplateRepository,
        document_hydrator: IDocumentHydrator,
        validation_service: ValidationService,
    ):
        self.pdf_extractor = pdf_extractor
        self.template_repo = template_repo
        self.document_hydrator = document_hydrator
        self.validation_service = validation_service

    def extract_and_create_template(
        self,
        pdf_path: Path,
        user_id: str,
        doc_type: str = "quotation",
        template_name: Optional[str] = None, # Added to pass to repo
    ) -> Tuple[Dict[str, Any], int]:
        """
        Orchestrates the template creation workflow:
        1. Validates inputs.
        2. Extracts structure from PDF using the InitialStrategy.
        3. Transforms the extracted HTML and fields.
        4. Saves the new template definition to the repository.
        """
        validation_error, status = self.validation_service.validate_doc_type(doc_type)
        if validation_error:
            return validation_error, status

        try:
            # 1. Extract
            # The LlamaPDFExtractor now returns a TemplateStructure object with validated data and cleaned HTML
            structure = self.pdf_extractor.analyze_pdf_vision(pdf_path)

            # 2. Extract data from the TemplateStructure object
            optimized_html = structure.layout_html
            validated_fields = structure.fields

            # 3. Load
            template_id = self.template_repo.save_template_definition(
                user_id=user_id,
                html=optimized_html,
                fields=validated_fields,
                name=template_name, 
                doc_type=doc_type,
            )

            new_template = self.template_repo.fetch_template(template_id)
            return {"success": True, "template": new_template}, 201

        except FileNotFoundError as e:
            logger.error(f"PDF not found for template creation: {e}")
            return {"error": f"PDF file not found: {pdf_path}"}, 404
        except Exception as e:
            logger.exception("Template extraction and creation failed.")
            return {"error": f"An unexpected error occurred: {str(e)}"}, 500

    def autofill(
        self,
        pdf_path: Path,
        template_id: str,
        user_id: str, # For authorization checks in repo layer
    ) -> Tuple[Dict[str, Any], int]:
        """
        Orchestrates the document autofill workflow:
        1. Fetches the template.
        2. Extracts data from the PDF using the AutofillStrategy.
        3. Hydrates the template's HTML with the extracted data.
        """
        try:
            # 1. Fetch Template
            template = self.template_repo.fetch_template(template_id)
            if not template:
                return {"error": f"Template with id {template_id} not found"}, 404
            
            # Authorization check can happen inside the repo or here
            if template.get('user_id') != user_id:
                return {"error": "You do not have permission to use this template"}, 403

            # 2. Extract Data
            schema = template.get("fields", [])
            if not schema:
                return {"error": "Template has no fields (schema) to extract against."}, 400

            strategy = AutofillStrategy(self.pdf_extractor)
            raw_extracted_data = strategy.extract(pdf_path, schema=schema)

            # Transform raw_extracted_data into the expected format for the hydrator
            # The hydrator expects a structure like TemplateStructure with a 'fields' key
            hydrator_data = {"fields": []}
            for field_key, field_value in raw_extracted_data.items():
                # Assuming raw_extracted_data is a flat dict of key-value pairs
                # and the schema contains the full field definitions
                matching_schema_field = next((f for f in schema if f.get("key") == field_key), None)
                if matching_schema_field:
                    hydrator_data["fields"].append({
                        "key": field_key,
                        "value": field_value,
                        "label": matching_schema_field.get("label"),
                        "field_type": matching_schema_field.get("field_type"),
                    })

            # 3. Hydrate HTML
            html_skeleton = template.get("layout_html", "")
            filled_html = self.document_hydrator.inject_data(html_skeleton, hydrator_data)
            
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

