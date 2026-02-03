"""
Template Database - DEPRECATED

This module is deprecated. Use the following instead:
- repositories.template_repo for database operations
- core.constants for enum values

This file re-exports from the new modules for backward compatibility only.
"""
import warnings

warnings.warn(
    "feature.template_uploader.template_db is deprecated. "
    "Use repositories.template_repo instead.",
    DeprecationWarning,
    stacklevel=2
)

# Re-export from new locations
from feature.template_uploader.repositories.template_repo import (
    create_template,
    add_template_fields,
    get_template,
    get_template_with_fields,
    get_templates_by_user,
    get_templates_by_company,
    delete_template,
    create_template_from_structure,
    TemplateRepositoryError,
    ValidationError,
)

from core.constants import (
    VALID_DOMAINS,
    VALID_SERVICE_LINES,
    VALID_DOC_TYPES,
    VALID_FIELD_TYPES,
)

__all__ = [
    "create_template",
    "add_template_fields",
    "get_template",
    "get_template_with_fields",
    "get_templates_by_user",
    "get_templates_by_company",
    "delete_template",
    "create_template_from_structure",
    "TemplateRepositoryError",
    "ValidationError",
    "VALID_DOMAINS",
    "VALID_SERVICE_LINES",
    "VALID_DOC_TYPES",
    "VALID_FIELD_TYPES",
]
