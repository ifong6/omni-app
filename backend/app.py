"""
Flask API Server

Main entry point for the OmnigenceAI backend API.
Provides REST endpoints for template management, quotation processing, and health checks.
"""
from pathlib import Path

import os

from flask import Flask
from flask_cors import CORS
from dotenv import load_dotenv

from api import template_bp, quotation_bp, health_bp, oauth_bp


def create_app() -> Flask:
    """
    Create and configure the Flask application.
    
    Returns:
        Configured Flask application instance
    """
    # Load env files early so routes can rely on os.getenv(...)
    repo_root = Path(__file__).resolve().parents[1]
    backend_dir = Path(__file__).resolve().parent

    load_dotenv(dotenv_path=repo_root / ".env", override=False)
    load_dotenv(dotenv_path=repo_root / ".env.local", override=False)
    load_dotenv(dotenv_path=backend_dir / ".env", override=False)
    load_dotenv(dotenv_path=backend_dir / ".env.local", override=True)

    app = Flask(__name__)
    # Allow all origins in development for debugging
    CORS(app, origins="*", allow_headers="*", methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"])

    # Secret key for session (used by OAuth state)
    app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-me")

    # Register API blueprints
    app.register_blueprint(quotation_bp)
    app.register_blueprint(template_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(oauth_bp)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, port=5001)
