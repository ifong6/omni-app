"""
API module - Flask blueprints and routes.

This module provides REST API endpoints for:
- Template management (CRUD operations)
- Quotation extraction
- Health checks
"""
from .controllers import template_bp, quotation_bp, health_bp, oauth_bp, finance_user_bp, onedrive_bp

__all__ = [
    "template_bp",
    "quotation_bp",
    "health_bp",
    "oauth_bp",
    "finance_user_bp",
    "onedrive_bp",
]
