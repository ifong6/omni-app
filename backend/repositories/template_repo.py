"""
Template Repository

Handles all database operations for templates and template_fields tables.
Uses Supabase as the database backend.

Database Schema:
- templates: id, user_id, domain, service_line, doc_type, name, layout_html, created_at, updated_at
- template_fields: id, template_id, key, label, field_type, order_index, section, metadata, created_at, updated_at
"""
from datetime import datetime
import os
from typing import List, Dict, Optional

from config.supabase_client import get_supabase_client
from core.constants import (
    VALID_DOMAINS,
    VALID_SERVICE_LINES,
    VALID_DOC_TYPES,
    VALID_FIELD_TYPES,
)


class TemplateRepositoryError(Exception):
    """Base exception for template repository operations."""
    pass


class ValidationError(TemplateRepositoryError):
    """Exception for validation errors."""
    pass


def _schema_table(client, table_name: str):
    """
    Return a schema-qualified Supabase table query builder.

    Supabase defaults to the `public` schema. If you moved your tables to a custom
    schema (e.g. `user_template_quotation`), set:

      TEMPLATE_DB_SCHEMA=user_template_quotation

    in your backend environment.
    """
    schema = os.getenv("TEMPLATE_DB_SCHEMA", "public").strip() or "public"
    # supabase-py supports schema selection via `client.schema("...").table("...")`
    return client.schema(schema).table(table_name)


def _validate_domain(domain: str) -> str:
    """Validate domain enum value."""
    if domain not in VALID_DOMAINS:
        raise ValidationError(
            f"Invalid domain '{domain}'. Valid values: {VALID_DOMAINS}"
        )
    return domain


def _validate_service_line(service_line: str) -> str:
    """Validate service_line enum value."""
    if service_line not in VALID_SERVICE_LINES:
        raise ValidationError(
            f"Invalid service_line '{service_line}'. Valid values: {VALID_SERVICE_LINES}"
        )
    return service_line


def _validate_doc_type(doc_type: str) -> str:
    """Validate doc_type enum value."""
    if doc_type not in VALID_DOC_TYPES:
        raise ValidationError(
            f"Invalid doc_type '{doc_type}'. Valid values: {VALID_DOC_TYPES}"
        )
    return doc_type


def _validate_field_type(field_type: str) -> str:
    """Validate field_type enum value."""
    if field_type not in VALID_FIELD_TYPES:
        raise ValidationError(
            f"Invalid field_type '{field_type}'. Valid values: {VALID_FIELD_TYPES}"
        )
    return field_type


def create_template(
    user_id: str,
    service_line: str,
    name: str,
    layout_html: str,
    domain: str = "engineering_finance",
    doc_type: str = "quotation",
) -> Dict:
    """
    Create a new template in the database.
    
    Args:
        user_id: UUID of the user who owns this template
        service_line: Service line type ('design' or 'inspection')
        name: Human-readable template name
        layout_html: HTML layout of the template
        domain: Domain classification (default: 'engineering_finance')
        doc_type: Document type (default: 'quotation')
    
    Returns:
        Created template dict with id and timestamps
        
    Raises:
        ValidationError: If any enum value is invalid
        TemplateRepositoryError: If database operation fails
    """
    # Validate enums
    _validate_domain(domain)
    _validate_service_line(service_line)
    _validate_doc_type(doc_type)
    
    client = get_supabase_client()
    
    template_data = {
        "user_id": user_id,
        "domain": domain,
        "service_line": service_line,
        "doc_type": doc_type,
        "name": name,
        "layout_html": layout_html,
    }
    
    try:
        response = _schema_table(client, "templates").insert(template_data).execute()
        
        if response.data and len(response.data) > 0:
            return response.data[0]
        else:
            raise TemplateRepositoryError("Failed to create template: No data returned")
            
    except Exception as e:
        if "ValidationError" in str(type(e).__name__):
            raise
        raise TemplateRepositoryError(f"Failed to create template: {str(e)}") from e


def add_template_fields(template_id: str, fields: List[Dict]) -> List[Dict]:
    """
    Add fields to a template.
    
    Args:
        template_id: UUID of the template
        fields: List of field definitions with keys:
            - key: Canonical field key (e.g., 'company_name')
            - label: Human-facing label (e.g., 'Company Name')
            - field_type: One of 'text', 'date', 'currency', 'number', 'table'
            - order_index: Display order (optional, defaults to position in list)
            - section: Section grouping (optional)
            - metadata: Additional configuration as dict (optional)
                - For table fields, should include 'columns' array
                - Can include 'source_header', 'required', etc.
    
    Returns:
        List of created field records
        
    Raises:
        ValidationError: If any field_type is invalid
        TemplateRepositoryError: If database operation fails
    """
    if not fields:
        return []
    
    client = get_supabase_client()
    
    # Prepare field records
    field_records = []
    for idx, field in enumerate(fields):
        # Validate field type
        field_type = field.get("field_type", "text")
        _validate_field_type(field_type)
        
        # Build metadata from extra fields
        metadata = field.get("metadata", {})
        
        # Move legacy fields into metadata if present
        if "source_header" in field and field["source_header"]:
            metadata["source_header"] = field["source_header"]
        if "required" in field:
            metadata["required"] = field["required"]
        
        # For table fields, ensure columns are in metadata
        if field_type == "table" and "columns" in field:
            metadata["columns"] = field["columns"]
        
        field_record = {
            "template_id": template_id,
            "key": field.get("key", ""),
            "label": field.get("label", field.get("key", "")),
            "field_type": field_type,
            "order_index": field.get("order_index", idx),
            "section": field.get("section"),
            "metadata": metadata,
        }
        field_records.append(field_record)
    
    try:
        response = _schema_table(client, "template_fields").insert(field_records).execute()
        
        if response.data:
            return response.data
        else:
            raise TemplateRepositoryError("Failed to add template fields: No data returned")
            
    except Exception as e:
        if "ValidationError" in str(type(e).__name__):
            raise
        raise TemplateRepositoryError(f"Failed to add template fields: {str(e)}") from e


def get_template(template_id: str) -> Optional[Dict]:
    """
    Get a template by ID (without fields).
    
    Args:
        template_id: UUID of the template
        
    Returns:
        Template dict or None if not found
    """
    client = get_supabase_client()
    
    try:
        response = (
            _schema_table(client, "templates")
            .select("*")
            .eq("id", template_id)
            .execute()
        )
        
        if response.data and len(response.data) > 0:
            return response.data[0]
        return None
        
    except Exception as e:
        raise TemplateRepositoryError(f"Failed to get template: {str(e)}") from e


def get_template_with_fields(template_id: str) -> Optional[Dict]:
    """
    Get a template with all its fields.
    
    Args:
        template_id: UUID of the template
        
    Returns:
        Template dict with 'fields' array, or None if not found
    """
    client = get_supabase_client()
    
    try:
        # Get template
        template_response = (
            _schema_table(client, "templates")
            .select("*")
            .eq("id", template_id)
            .execute()
        )
        
        if not template_response.data or len(template_response.data) == 0:
            return None
        
        template = template_response.data[0]
        
        # Get fields
        fields_response = (
            _schema_table(client, "template_fields")
            .select("*")
            .eq("template_id", template_id)
            .order("order_index")
            .execute()
        )
        
        # Flatten metadata into field dict for backward compatibility
        fields = []
        for field in fields_response.data or []:
            field_dict = {
                "id": field["id"],
                "template_id": field["template_id"],
                "key": field["key"],
                "label": field["label"],
                "field_type": field["field_type"],
                "order_index": field["order_index"],
                "section": field["section"],
                "metadata": field.get("metadata", {}),
            }
            
            # Extract common metadata fields for backward compatibility
            metadata = field.get("metadata", {})
            if "source_header" in metadata:
                field_dict["source_header"] = metadata["source_header"]
            if "required" in metadata:
                field_dict["required"] = metadata["required"]
            if "columns" in metadata:
                field_dict["columns"] = metadata["columns"]
                
            fields.append(field_dict)
        
        template["fields"] = fields
        return template
        
    except Exception as e:
        raise TemplateRepositoryError(f"Failed to get template with fields: {str(e)}") from e


def get_templates_by_user(
    user_id: str,
    doc_type: Optional[str] = None,
    service_line: Optional[str] = None,
    domain: str = "engineering_finance",
) -> List[Dict]:
    """
    Get all templates for a user with optional filtering.
    
    Args:
        user_id: UUID of the user
        doc_type: Optional document type filter
        service_line: Optional service line filter
        domain: Domain filter (default: 'engineering_finance')
        
    Returns:
        List of templates with their fields
    """
    client = get_supabase_client()
    
    try:
        # Build query
        query = (
            _schema_table(client, "templates")
            .select("*")
            .eq("user_id", user_id)
            .eq("domain", domain)
        )
        
        if doc_type:
            _validate_doc_type(doc_type)
            query = query.eq("doc_type", doc_type)
            
        if service_line:
            _validate_service_line(service_line)
            query = query.eq("service_line", service_line)
        
        response = query.order("created_at", desc=True).execute()
        templates = response.data or []
        
        # Get fields for each template
        for template in templates:
            fields_response = (
                _schema_table(client, "template_fields")
                .select("*")
                .eq("template_id", template["id"])
                .order("order_index")
                .execute()
            )
            
            # Flatten metadata for backward compatibility
            fields = []
            for field in fields_response.data or []:
                field_dict = {
                    "id": field["id"],
                    "template_id": field["template_id"],
                    "key": field["key"],
                    "label": field["label"],
                    "field_type": field["field_type"],
                    "order_index": field["order_index"],
                    "section": field["section"],
                    "metadata": field.get("metadata", {}),
                }
                
                metadata = field.get("metadata", {})
                if "source_header" in metadata:
                    field_dict["source_header"] = metadata["source_header"]
                if "required" in metadata:
                    field_dict["required"] = metadata["required"]
                if "columns" in metadata:
                    field_dict["columns"] = metadata["columns"]
                    
                fields.append(field_dict)
            
            template["fields"] = fields
        
        return templates
        
    except Exception as e:
        if "ValidationError" in str(type(e).__name__):
            raise
        raise TemplateRepositoryError(f"Failed to get templates: {str(e)}") from e


# Backward compatibility alias
def get_templates_by_company(
    company_id: str,
    doc_type: Optional[str] = None,
    service_line: Optional[str] = None,
) -> List[Dict]:
    """
    Backward compatible function - maps company_id to user_id.
    
    DEPRECATED: Use get_templates_by_user instead.
    """
    return get_templates_by_user(
        user_id=company_id,
        doc_type=doc_type,
        service_line=service_line,
    )


def delete_template(template_id: str) -> bool:
    """
    Delete a template and all its fields.
    
    Note: Fields are automatically deleted via CASCADE in the database schema.
    
    Args:
        template_id: UUID of the template to delete
        
    Returns:
        True if deleted successfully
        
    Raises:
        TemplateRepositoryError: If deletion fails
    """
    client = get_supabase_client()
    
    try:
        response = (
            _schema_table(client, "templates")
            .delete()
            .eq("id", template_id)
            .execute()
        )
        
        # Supabase returns the deleted records
        return True
        
    except Exception as e:
        raise TemplateRepositoryError(f"Failed to delete template: {str(e)}") from e


def update_template(
    template_id: str,
    name: Optional[str] = None,
    layout_html: Optional[str] = None,
    service_line: Optional[str] = None,
) -> Optional[Dict]:
    """
    Update a template's basic info.
    
    Args:
        template_id: UUID of the template
        name: New name (optional)
        layout_html: New HTML layout (optional)
        service_line: New service line (optional)
        
    Returns:
        Updated template dict or None if not found
        
    Raises:
        ValidationError: If service_line is invalid
        TemplateRepositoryError: If update fails
    """
    client = get_supabase_client()
    
    update_data = {"updated_at": datetime.utcnow().isoformat()}
    
    if name is not None:
        update_data["name"] = name
    if layout_html is not None:
        update_data["layout_html"] = layout_html
    if service_line is not None:
        _validate_service_line(service_line)
        update_data["service_line"] = service_line
    
    try:
        response = (
            _schema_table(client, "templates")
            .update(update_data)
            .eq("id", template_id)
            .execute()
        )
        
        if response.data and len(response.data) > 0:
            return response.data[0]
        return None
        
    except Exception as e:
        if "ValidationError" in str(type(e).__name__):
            raise
        raise TemplateRepositoryError(f"Failed to update template: {str(e)}") from e


def create_template_from_structure(
    user_id: str,
    structure: Dict,
    name: Optional[str] = None,
    service_line: str = "design",
) -> Dict:
    """
    Create a template from an extracted structure.
    
    This is a convenience function that creates a template and its fields
    from the structure returned by extract_template_structure().
    
    Args:
        user_id: UUID of the user who owns this template
        structure: Template structure from extract_template_structure()
            Expected keys: doc_type, fields, layout_html
        name: Optional template name (auto-generated if not provided)
        service_line: Service line type (default: 'design')
        
    Returns:
        Created template with fields
    """
    doc_type = structure.get("doc_type", "quotation")
    
    # Validate doc_type, map unsupported types to quotation for MVP
    if doc_type not in VALID_DOC_TYPES:
        doc_type = "quotation"
    
    if not name:
        name = f"{doc_type.title()} Template - {service_line.title()}"
    
    # Create template
    template = create_template(
        user_id=user_id,
        service_line=service_line,
        name=name,
        layout_html=structure.get("layout_html", ""),
        doc_type=doc_type,
    )
    
    # Add fields
    fields = structure.get("fields", [])
    if fields:
        add_template_fields(template["id"], fields)
    
    # Return template with fields
    return get_template_with_fields(template["id"])


def find_matching_template(
    user_id: str,
    service_line: str,
    doc_type: str = "quotation",
    domain: str = "engineering_finance",
) -> Optional[Dict]:
    """
    Find a template matching the given criteria.
    
    Used for template routing/selection based on taxonomy.
    
    Args:
        user_id: UUID of the user
        service_line: Service line to match
        doc_type: Document type to match
        domain: Domain to match
        
    Returns:
        Matching template with fields, or None if not found
    """
    templates = get_templates_by_user(
        user_id=user_id,
        doc_type=doc_type,
        service_line=service_line,
        domain=domain,
    )
    
    if templates:
        # Return the most recently created matching template
        return templates[0]
    
    return None
