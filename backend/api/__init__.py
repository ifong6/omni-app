"""
API module - Flask blueprints and routes.

This module provides REST API endpoints for:
- Template management (CRUD operations)
- Quotation extraction
- Health checks
"""
from .template_routes import template_bp
from .quotation_routes import quotation_bp
from .health_routes import health_bp
from .oauth_routes import oauth_bp

__all__ = [
    "template_bp",
    "quotation_bp",
    "health_bp",
    "oauth_bp",
]
