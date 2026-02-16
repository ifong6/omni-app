"""
Document API routes.

Provides CRUD endpoints for saved/converted documents stored in Supabase.
"""
import os
from uuid import UUID
from flask import Blueprint, request, jsonify
from feature.template_engine.load.repositories.repo_client import SupabaseDB

document_bp = Blueprint("document", __name__, url_prefix="/api")

_DEFAULT_SCHEMA = os.getenv("TPL_SCHEMA", "user_template_quotation")
_table_ensured = False


def _get_db() -> SupabaseDB:
    schema = os.getenv("TPL_SCHEMA", _DEFAULT_SCHEMA).strip() or _DEFAULT_SCHEMA
    db = SupabaseDB(schema=schema)
    db.connect()
    return db


def _ensure_table(db: SupabaseDB):
    """Create the documents table if it doesn't exist yet."""
    global _table_ensured
    if _table_ensured:
        return
    schema = os.getenv("TPL_SCHEMA", _DEFAULT_SCHEMA).strip() or _DEFAULT_SCHEMA
    db.execute_query(f"""
        CREATE TABLE IF NOT EXISTS {schema}.documents (
            id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id     UUID NOT NULL,
            template_id UUID,
            template_name TEXT NOT NULL DEFAULT '',
            doc_type    TEXT NOT NULL DEFAULT 'quotation',
            file_name   TEXT NOT NULL DEFAULT '',
            field_values JSONB DEFAULT '{{}}'::jsonb,
            line_items  JSONB DEFAULT '[]'::jsonb,
            html        TEXT,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        );
    """, fetch_results=False)
    _table_ensured = True


def _is_valid_uuid(value: str) -> bool:
    try:
        UUID(value)
        return True
    except (ValueError, TypeError):
        return False


# ── List documents ────────────────────────────────────────────────────────────

@document_bp.route("/documents", methods=["GET"])
def list_documents():
    """
    List documents for a user, optionally filtered by doc_type.

    Query params:
        - user_id  (required)
        - doc_type (optional)
    """
    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    doc_type = request.args.get("doc_type")

    try:
        db = _get_db()
        _ensure_table(db)
        filters = {"user_id": user_id}
        if doc_type:
            filters["doc_type"] = doc_type

        rows = db.run("select", "documents", filters=filters)
        if rows is None:
            rows = []

        # Sort newest first
        rows.sort(key=lambda r: r.get("created_at", ""), reverse=True)

        # Serialise for JSON (datetime objects → ISO strings)
        documents = []
        for row in rows:
            documents.append(_serialise_doc(row))

        return jsonify({"documents": documents}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Get single document ──────────────────────────────────────────────────────

@document_bp.route("/documents/<document_id>", methods=["GET"])
def get_document(document_id: str):
    if not _is_valid_uuid(document_id):
        return jsonify({"error": "Invalid document ID"}), 400

    try:
        db = _get_db()
        _ensure_table(db)
        rows = db.run("select", "documents", filters={"id": document_id})
        if not rows:
            return jsonify({"error": "Document not found"}), 404
        return jsonify({"document": _serialise_doc(rows[0])}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Create document ──────────────────────────────────────────────────────────

@document_bp.route("/documents", methods=["POST"])
def create_document():
    """
    Save a new document.

    JSON body:
        - user_id       (required)
        - template_id   (optional, UUID)
        - template_name (optional)
        - doc_type      (optional, default 'quotation')
        - file_name     (optional)
        - field_values  (optional, object)
        - line_items    (optional, array)
        - html          (optional, string)
    """
    body = request.get_json(silent=True) or {}

    user_id = body.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    template_id = body.get("template_id") or None
    if template_id and not _is_valid_uuid(template_id):
        template_id = None

    data = {
        "user_id": user_id,
        "template_name": body.get("template_name", ""),
        "doc_type": body.get("doc_type", "quotation"),
        "file_name": body.get("file_name", ""),
        "field_values": body.get("field_values", {}),
        "line_items": body.get("line_items", []),
        "html": body.get("html"),
    }

    if template_id:
        data["template_id"] = template_id

    try:
        db = _get_db()
        _ensure_table(db)
        rows = db.run("insert", "documents", data=data)
        if not rows:
            return jsonify({"error": "Failed to create document"}), 500
        return jsonify({"document": _serialise_doc(rows[0])}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Delete document ──────────────────────────────────────────────────────────

@document_bp.route("/documents/<document_id>", methods=["DELETE"])
def delete_document(document_id: str):
    if not _is_valid_uuid(document_id):
        return jsonify({"error": "Invalid document ID"}), 400

    try:
        db = _get_db()
        _ensure_table(db)
        db.run("delete", "documents", filters={"id": document_id})
        return jsonify({"message": "Document deleted"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Helpers ──────────────────────────────────────────────────────────────────

def _serialise_doc(row: dict) -> dict:
    """Convert a database row to a JSON-safe dict."""
    doc = dict(row)
    for key in ("created_at", "updated_at"):
        val = doc.get(key)
        if val and hasattr(val, "isoformat"):
            doc[key] = val.isoformat()
    # Ensure id is a string
    if "id" in doc:
        doc["id"] = str(doc["id"])
    if "user_id" in doc:
        doc["user_id"] = str(doc["user_id"])
    if "template_id" in doc and doc["template_id"]:
        doc["template_id"] = str(doc["template_id"])
    return doc
