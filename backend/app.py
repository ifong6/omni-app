"""
Flask API server for document conversion
"""
from flask import Flask
from flask_cors import CORS

from api.quotation_routes import quotation_bp
from api.template_routes import template_bp
from api.health_routes import health_bp


def create_app() -> Flask:
    app = Flask(__name__)
    CORS(app)

    app.register_blueprint(quotation_bp)
    app.register_blueprint(template_bp)
    app.register_blueprint(health_bp)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, port=5000)
