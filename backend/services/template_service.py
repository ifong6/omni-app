"""
Template Service

Business logic layer for template operations.
Handles use cases for template extraction, listing, retrieval, and autofill.
"""
from pathlib import Path
from datetime import datetime
from typing import Optional, Tuple, Dict, Any

from core.constants import VALID_SERVICE_LINES, VALID_DOC_TYPES
from core.extraction.quote_extractor import extract_quotation
from core.extraction.template_extractor import (
    extract_template_structure,
    match_template_to_structure,
    autofill_template,
)
from repositories.template_repo import (
    create_template_from_structure,
    get_templates_by_user,
    get_template_with_fields,
    delete_template,
    find_matching_template,
)


def extract_template_usecase(
    pdf_path: Path,
    user_id: str,
    service_line: str,
    doc_type: str = "quotation",
    template_name: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    """
    Extract template structure from a PDF and save it to the database.
    
    Args:
        pdf_path: Path to the PDF file
        user_id: UUID of the user creating the template
        service_line: Service line type ('design' or 'inspection')
        doc_type: Document type (default: 'quotation')
        template_name: Optional custom name for the template
        
    Returns:
        Tuple of (response_dict, status_code)
    """
    # Validate service_line
    if service_line not in VALID_SERVICE_LINES:
        return {
            "error": f"Invalid service_line '{service_line}'. Valid values: {VALID_SERVICE_LINES}"
        }, 400
    
    # Validate doc_type
    if doc_type not in VALID_DOC_TYPES:
        return {
            "error": f"Invalid doc_type '{doc_type}'. Valid values: {VALID_DOC_TYPES}"
        }, 400
    
    try:
        # Extract structure from PDF
        structure = extract_template_structure(pdf_path, doc_type=doc_type)
        
        # Create template in database
        template = create_template_from_structure(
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


def list_templates_usecase(
    user_id: str,
    doc_type: Optional[str] = None,
    service_line: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    """
    List all templates for a user with optional filtering.
    
    Args:
        user_id: UUID of the user
        doc_type: Optional document type filter
        service_line: Optional service line filter
        
    Returns:
        Tuple of (response_dict, status_code)
    """
    # Validate filters if provided
    if doc_type and doc_type not in VALID_DOC_TYPES:
        return {
            "error": f"Invalid doc_type '{doc_type}'. Valid values: {VALID_DOC_TYPES}"
        }, 400
    
    if service_line and service_line not in VALID_SERVICE_LINES:
        return {
            "error": f"Invalid service_line '{service_line}'. Valid values: {VALID_SERVICE_LINES}"
        }, 400
    
    try:
        templates = get_templates_by_user(
            user_id=user_id,
            doc_type=doc_type,
            service_line=service_line,
        )
        return {"success": True, "templates": templates}, 200
        
    except Exception as e:
        return {"error": f"Failed to list templates: {str(e)}"}, 500


def get_template_usecase(template_id: str) -> Tuple[Dict[str, Any], int]:
    """
    Get a single template by ID with all its fields.
    
    Args:
        template_id: UUID of the template
        
    Returns:
        Tuple of (response_dict, status_code)
    """
    try:
        template = get_template_with_fields(template_id)
        
        if not template:
            return {"error": "Template not found"}, 404
            
        return {"success": True, "template": template}, 200
        
    except Exception as e:
        return {"error": f"Failed to get template: {str(e)}"}, 500


def delete_template_usecase(template_id: str) -> Tuple[Dict[str, Any], int]:
    """
    Delete a template and all its fields.
    
    Args:
        template_id: UUID of the template to delete
        
    Returns:
        Tuple of (response_dict, status_code)
    """
    try:
        # Check if template exists first
        template = get_template_with_fields(template_id)
        if not template:
            return {"error": "Template not found"}, 404
        
        delete_template(template_id)
        return {"success": True, "message": "Template deleted successfully"}, 200
        
    except Exception as e:
        return {"error": f"Failed to delete template: {str(e)}"}, 500


def autofill_usecase(
    pdf_path: Path,
    user_id: str,
    service_line: str,
    doc_type: str = "quotation",
    template_id: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    """
    Extract data from a PDF and autofill a template.
    
    If template_id is provided, uses that specific template.
    Otherwise, attempts to find a matching template based on the routing criteria
    (user_id, service_line, doc_type).
    
    Args:
        pdf_path: Path to the PDF file to extract data from
        user_id: UUID of the user
        service_line: Service line for template routing
        doc_type: Document type for template routing
        template_id: Optional specific template ID to use
        
    Returns:
        Tuple of (response_dict, status_code)
    """
    # Validate service_line
    if service_line not in VALID_SERVICE_LINES:
        return {
            "error": f"Invalid service_line '{service_line}'. Valid values: {VALID_SERVICE_LINES}"
        }, 400
    
    # Validate doc_type
    if doc_type not in VALID_DOC_TYPES:
        return {
            "error": f"Invalid doc_type '{doc_type}'. Valid values: {VALID_DOC_TYPES}"
        }, 400
    
    try:
        # Extract data from PDF
        extraction_result = extract_quotation(pdf_path)
        extracted_data = extraction_result.get("data", {})
        
        # Get template (either specific or by routing)
        if template_id:
            template = get_template_with_fields(template_id)
            if not template:
                return {"error": "Template not found"}, 404
        else:
            # Try to find a matching template using taxonomy routing
            template = find_matching_template(
                user_id=user_id,
                service_line=service_line,
                doc_type=doc_type,
            )
            
            if not template:
                # If no template found by routing, try structure-based matching
                # as a fallback (for backward compatibility)
                structure = extract_template_structure(pdf_path, doc_type=doc_type)
                existing_templates = get_templates_by_user(user_id, doc_type)
                
                if existing_templates:
                    template = match_template_to_structure(structure, existing_templates)
                
                if not template:
                    return {
                        "error": "No matching template found",
                        "suggestion": f"Create a template first using /api/extract/template with service_line='{service_line}'",
                        "routing": {
                            "user_id": user_id,
                            "service_line": service_line,
                            "doc_type": doc_type,
                        }
                    }, 404
        
        # Autofill the template with extracted data
        filled_template = autofill_template(template, extracted_data)
        filled_template["filled_at"] = datetime.utcnow().isoformat() + "Z"
        
        return {
            "success": True,
            "template": filled_template,
            "html": extraction_result.get("html"),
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


# Backward compatibility functions (deprecated)
def extract_template_usecase_compat(
    pdf_path: Path,
    doc_type: str,
    company_id: str,
    template_name: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    """
    DEPRECATED: Use extract_template_usecase instead.
    
    This function maintains backward compatibility with the old API
    that used company_id instead of user_id.
    """
    return extract_template_usecase(
        pdf_path=pdf_path,
        user_id=company_id,  # Map company_id to user_id
        service_line="design",  # Default to design
        doc_type=doc_type,
        template_name=template_name,
    )
