"""
FastAPI application factory for the Document Template Parser.

Usage:
    from backend.feature.document_template_parser.api.app import create_app
    app = create_app()

    # Or run directly:
    # uvicorn backend.feature.document_template_parser.api.app:app --reload
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routes.jobs import router as jobs_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="Document Template Parser",
        description="PDF-to-React agentic pipeline. Converts PDF documents into pixel-perfect React components.",
        version="1.0.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(jobs_router, prefix="/api/v1")

    @app.get("/api/v1/health")
    async def health():
        return {"status": "ok", "service": "document_template_parser"}

    return app


# Default app instance for uvicorn
app = create_app()
