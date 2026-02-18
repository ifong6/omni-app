import os
from typing import Optional

from supabase import create_client, Client

TEMPLATE_BUCKET = "Finance_Form_Templates_Bucket"

_supabase: Optional[Client] = None


def _get_supabase_client() -> Client:
    """
    Lazily create the Supabase client.

    This module is imported by the app at startup; we intentionally avoid
    connecting/validating env vars at import-time so the app can run in dev/test
    without Supabase configured.
    """
    global _supabase
    if _supabase is not None:
        return _supabase

    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_KEY")

    if not supabase_url or not supabase_key:
        raise RuntimeError(
            "Supabase storage is not configured. Set SUPABASE_URL and "
            "SUPABASE_SERVICE_ROLE_KEY (or SUPABASE_KEY) to enable uploads."
        )

    _supabase = create_client(supabase_url, supabase_key)
    return _supabase


def upload_template_html(*, user_id: str, template_id: str, html: str) -> str:
    object_path = f"templates/{user_id}/{template_id}.html"
    data = html.encode("utf-8") # Supabase expects bytes

    supabase = _get_supabase_client()
    supabase.storage.from_(TEMPLATE_BUCKET).upload(
        path=object_path,
        file=data,
        file_options={"content-type": "text/html; charset=utf-8"},
    )

    return object_path


def download_template_html(object_path: str) -> str:
    """
    Download HTML template from Supabase Storage.
    
    Args:
        object_path: Path to the HTML file in storage (e.g., "templates/{user_id}/{template_id}.html")
    
    Returns:
        HTML content as string
    
    Raises:
        RuntimeError: If storage is not configured or file not found
    """
    supabase = _get_supabase_client()
    response = supabase.storage.from_(TEMPLATE_BUCKET).download(object_path)
    
    if response is None:
        raise RuntimeError(f"Template HTML not found at path: {object_path}")
    
    return response.decode("utf-8")