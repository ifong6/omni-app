"""
Repository layer for database operations.

This module provides data access for:
- templates: Document template definitions
- template_fields: Field definitions for templates

Note: Constants (VALID_DOMAINS, etc.) are now in core.constants
"""
from .template_repo import (
    # Template operations
    create_template,
    get_template,
    get_template_with_fields,
    get_templates_by_user,
    get_templates_by_company,  # Deprecated alias
    delete_template,
    update_template,
    create_template_from_structure,
    find_matching_template,
    
    # Field operations
    add_template_fields,
    
    # Exceptions
    TemplateRepositoryError,
    ValidationError,
)

# Re-export constants for backward compatibility
from core.constants import (
    VALID_DOMAINS,
    VALID_SERVICE_LINES,
    VALID_DOC_TYPES,
    VALID_FIELD_TYPES,
)

__all__ = [
    # Template operations
    "create_template",
    "get_template",
    "get_template_with_fields",
    "get_templates_by_user",
    "get_templates_by_company",
    "delete_template",
    "update_template",
    "create_template_from_structure",
    "find_matching_template",
    
    # Field operations
    "add_template_fields",
    
    # Constants (from core.constants)
    "VALID_DOMAINS",
    "VALID_SERVICE_LINES",
    "VALID_DOC_TYPES",
    "VALID_FIELD_TYPES",
    
    # Exceptions
    "TemplateRepositoryError",
    "ValidationError",
]
