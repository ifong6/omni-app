"""
Repository layer for database operations.

This module provides data access for:
- templates: Document template definitions
- template_fields: Field definitions for templates

Note: Constants (VALID_DOMAINS, etc.) are in core.constants
"""
from .template_repo import (
    # Class
    SupabaseTemplateRepository,

    # Template operations (backward compatibility functions)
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
)

# Alias for backward compatibility
TemplateRepository = SupabaseTemplateRepository

from .repo_client import SupabaseDB
from .exceptions import TemplateRepositoryError, ValidationError
from .dtos import TemplateFieldDTO

__all__ = [
    # Classes
    "SupabaseTemplateRepository",
    "TemplateRepository",  # Alias for backward compatibility
    "SupabaseDB",
    "TemplateFieldDTO",
    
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
    
    # Exceptions
    "TemplateRepositoryError",
    "ValidationError",
]
