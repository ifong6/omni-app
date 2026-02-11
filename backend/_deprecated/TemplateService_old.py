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
from feature.template_engine.extract.strategies import AutofillStrategy
from feature.template_engine.models.template_models import FormField
from .validation_service import ValidationService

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
        doc_type: str = "quotation",
        template_name: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], int]:
        # #region agent log
        with open('/Users/keven/Desktop/omni-app/.cursor/debug.log', 'a') as f:
            f.write(json.dumps({"sessionId": "debug-session", "runId": "run1", "hypothesisId": "C", "location": "TemplateService.py:create_template_from_pdf:entry", "message": "create_template_from_pdf called", "data": {"pdf_path": str(pdf_path), "user_id": user_id, "doc_type": doc_type, "template_name": template_name}}))
            f.write('\n')
        # #endregion

        """
        Orchestrates the template creation workflow following the E-T-L pattern:
            1. Validates inputs and tokens.
            2. Extract: Extracts structure from PDF using the IPDFParser.
            3. Transform: Optimizes HTML and maps data.
            4. Future Agent: AI Polishing for visual fidelity.
            5. Validate: Runs comprehensive validation on structure before load.
            6. Load: Persists the new template definition.
        """

        validation_error, status = self.validation_service.validate_doc_type(doc_type)
        if validation_error:
            return validation_error, status

        try:
            # #region agent log
            with open('/Users/keven/Desktop/omni-app/.cursor/debug.log', 'a') as f:
                f.write(json.dumps({"sessionId": "debug-session", "runId": "run1", "hypothesisId": "C", "location": "TemplateService.py:create_template_from_pdf:pdf_path_before_analyze", "message": "PDF path before analyze_pdf_vision", "data": {"pdf_path": str(pdf_path)}}))
                f.write('\n')
            # #endregion

            # PHASE 1. Extract - Get raw structure from PDF per ETL plan
            raw_structure = self.pdf_parser.analyze_pdf_vision(pdf_path)
            raw_html = raw_structure.get("layout_html", "")
            raw_fields = raw_structure.get("fields", [])

            # #region agent log
            with open('/Users/keven/Desktop/omni-app/.cursor/debug.log', 'a') as f:
                f.write(json.dumps({"sessionId": "debug-session", "runId": "run1", "hypothesisId": "C", "location": "TemplateService.py:create_template_from_pdf:raw_html_before_optimize", "message": "Raw HTML before optimize_to_grid", "data": {"raw_html_length": len(raw_html)}}))
                f.write('\n')
            # #endregion

            # PHASE 2. Structural Transformation (BeautifulSoup Cleanup)
            optimized_html = self.html_transformer.optimize_to_grid(raw_html)
            validated_fields = self.html_transformer.map_to_pydantic(raw_fields)

            # PHASE 2b. Logo Injection — embed extracted logo into HTML layout
            logo_data_uri = raw_structure.get("logo_data_uri")
            if logo_data_uri and hasattr(self.html_transformer, "inject_logo"):
                optimized_html = self.html_transformer.inject_logo(optimized_html, logo_data_uri)
                logger.info("Company logo injected into template HTML.")

            # ======================================================================
            # FUTURE LONG-TERM GOAL: AI VISUAL POLISHER AGENT
            # ======================================================================
            # This stage will take the structural HTML and a screenshot of the PDF
            # to generate document-specific CSS overrides for 100% visual fidelity.
            
            # 1. Convert PDF to image for the multimodal model
            # screenshot_path = self._convert_pdf_to_image(pdf_path)
            
            # 2. Ask Vision Agent to compare screenshot vs cleaned HTML
            # ai_style_block = self.style_agent.generate_fidelity_css(
            #     screenshot=screenshot_path, 
            #     html_skeleton=optimized_html,
            #     target_fidelity="high"
            # )
            
            # 3. Inject the AI-generated CSS overrides into the document
            # optimized_html = self.html_transformer.inject_ai_styles(optimized_html, ai_style_block)
            # ======================================================================

            # PHASE 3. Validate - Comprehensive validation before persisting 
            validation_error, status = self.validation_service.validate_template_structure(
                layout_html=optimized_html,
                fields=validated_fields,
                doc_type=doc_type
            )
            if validation_error:
                return validation_error, status

            # #region agent log
            with open('/Users/keven/Desktop/omni-app/.cursor/debug.log', 'a') as f:
                f.write(json.dumps({"sessionId": "debug-session", "runId": "run1", "hypothesisId": "C", "location": "TemplateService.py:create_template_from_pdf:before_save_template_definition", "message": "Before saving template definition", "data": {"user_id": user_id, "optimized_html_length": len(optimized_html), "validated_fields_count": len(validated_fields)}}))
                f.write('\n')
            # #endregion

            # PHASE 4. Load - Persist the template definition per ETL plan
            template_id = self.template_repo.save_template_definition(
                user_id=user_id,
                html=optimized_html,
                fields=validated_fields,
                name=template_name,
                doc_type=doc_type,
            )

            # 5. Return - Fetch and return the created template
            new_template = self.template_repo.fetch_template(template_id)

            # #region agent log
            with open('/Users/keven/Desktop/omni-app/.cursor/debug.log', 'a') as f:
                f.write(json.dumps({"sessionId": "debug-session", "runId": "run1", "hypothesisId": "C", "location": "TemplateService.py:create_template_from_pdf:exit", "message": "create_template_from_pdf returning", "data": {"new_template_id": new_template.get("id"), "success": True}}))
                f.write('\n')
            # #endregion
            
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
        Orchestrates the document autofill workflow following the ETL plan.
        """
        try:
            # 1. Fetch and validate Template structure as per ETL ground rules
            template = self.template_repo.fetch_template(template_id)
            if not template:
                return {"error": f"Template with id {template_id} not found"}, 404

            # Authorization check
            if template.get('user_id') != user_id:
                return {"error": "You do not have permission to use this template"}, 403

            # Validate template structure before processing
            validation_error, status = self.validation_service.validate_template_structure(
                layout_html=template.get("layout_html", ""),
                fields=template.get("fields", []),
                doc_type=template.get("doc_type", "quotation")
            )
            if validation_error:
                return validation_error, status

            # 2. Extract Data using AutofillStrategy
            schema = template.get("fields", [])
            if not schema:
                return {"error": "Template has no fields (schema) to extract against."}, 400

            strategy = AutofillStrategy(self.pdf_parser)
            extracted_data = strategy.extract(pdf_path, schema=schema)

            # Transform extracted data into the format expected by the hydrator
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

            # 3. Hydrate HTML following data anchoring rules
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