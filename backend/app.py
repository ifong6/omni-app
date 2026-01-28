"""
Flask API Server

Main entry point for the OmnigenceAI backend API.
Provides REST endpoints for template management, quotation processing, and health checks.
"""
from flask import Flask
from flask_cors import CORS

from api import template_bp, quotation_bp, health_bp


def create_app() -> Flask:
    """
    Create and configure the Flask application.
    
    Returns:
        Configured Flask application instance
    """
    app = Flask(__name__)
    CORS(app)

    # Register API blueprints
    app.register_blueprint(quotation_bp)
    app.register_blueprint(template_bp)
    app.register_blueprint(health_bp)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, port=5000)
