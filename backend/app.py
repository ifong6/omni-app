"""
Flask API Server

Main entry point for the OmnigenceAI backend API.
Provides REST endpoints for template management, quotation processing, and health checks.
"""
from pathlib import Path

from flask import Flask, request, jsonify
from dotenv import load_dotenv

from api import template_bp, quotation_bp, health_bp, oauth_bp, finance_user_bp, onedrive_bp
from api.controllers.workspace_controller import workspace_bp
from feature.batch_upload import batch_upload_bp

import os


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
    load_dotenv(dotenv_path=repo_root / ".env.local", override=True)
    load_dotenv(dotenv_path=backend_dir / ".env", override=True)
    load_dotenv(dotenv_path=backend_dir / ".env.local", override=True)

    app = Flask(__name__)
    # Enable CORS for frontend dev server - using manual handlers for Safari compatibility
    # Accept any localhost origin (Vite may start on 5173, 5174, etc.)
    def _cors_origin():
        origin = request.headers.get('Origin', '')
        if origin and 'localhost' in origin:
            return origin
        return 'http://localhost:5173'

    @app.before_request
    def handle_preflight():
        if request.method == "OPTIONS":
            response = Flask.response_class()
            response.headers["Access-Control-Allow-Origin"] = _cors_origin()
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Requested-With, Accept"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS, PATCH"
            response.headers["Access-Control-Allow-Credentials"] = "false"
            response.headers["Access-Control-Max-Age"] = "3600"
            return response

    @app.after_request
    def after_request(response):
        response.headers['Access-Control-Allow-Origin'] = _cors_origin()
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With, Accept'
        response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS, PATCH'
        response.headers['Access-Control-Allow-Credentials'] = 'false'
        response.headers['Access-Control-Max-Age'] = '3600'
        return response

    # Secret key for session (used by OAuth state)
    app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-me")

    # Register API blueprints
    app.register_blueprint(quotation_bp)
    app.register_blueprint(template_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(oauth_bp)
    app.register_blueprint(finance_user_bp)
    app.register_blueprint(onedrive_bp)
    app.register_blueprint(batch_upload_bp)
    app.register_blueprint(workspace_bp)

    return app


if __name__ == "__main__":
    app = create_app()
    # Use port 5001 to avoid macOS AirPlay Receiver conflict on port 5000
    import os
    port = int(os.environ.get('PORT', 5001))
    # BIND_HOST=0.0.0.0 exposes the server on the LAN (e.g. for the iOS client).
    host = os.environ.get('BIND_HOST', '127.0.0.1')
    # The Werkzeug debugger allows remote code execution, so only enable it on loopback.
    debug = host in ('127.0.0.1', 'localhost')
    print(f"Starting Flask server on http://{host}:{port} (debug={debug})")
    app.run(debug=debug, port=port, host=host, threaded=True)
