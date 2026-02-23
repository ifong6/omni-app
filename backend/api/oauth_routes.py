"""
OAuth routes — server-side authorization code flow for Google Drive & OneDrive.

Flow:
  1. Frontend redirects user to  GET /api/auth/<provider>/authorize?user_id=<uuid>
  2. This endpoint builds the real OAuth URL (with server-side client_id) and redirects
  3. Provider redirects back to  GET /api/auth/<provider>/callback  with ?code=...&state=...
  4. We exchange the code for tokens, store the mapping, and redirect user to the frontend
"""

import os
import secrets
from urllib.parse import urlencode

from flask import Blueprint, redirect, request, session

oauth_bp = Blueprint("oauth", __name__, url_prefix="/api/auth")

# Frontend callback URL — after OAuth completes, we redirect the user here
FRONTEND_CALLBACK = os.getenv(
    "OAUTH_FRONTEND_CALLBACK", "http://localhost:5173/finance/oauth/callback"
)


# ──────────────────────────── Google Drive ────────────────────────────


@oauth_bp.route("/google/authorize")
def google_authorize():
    user_id = request.args.get("user_id")
    if not user_id:
        return {"error": "user_id is required"}, 400

    client_id = os.getenv("GOOGLE_OAUTH_CLIENT_ID", "")
    if not client_id:
        return {"error": "GOOGLE_OAUTH_CLIENT_ID not configured"}, 500

    # Store user_id in session so we can retrieve it in the callback
    state = secrets.token_urlsafe(32)
    session[f"oauth_state_{state}"] = {
        "user_id": user_id,
        "provider": "google_drive",
    }

    params = {
        "client_id": client_id,
        "redirect_uri": _google_callback_uri(),
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/drive.readonly",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return redirect(f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}")


@oauth_bp.route("/google/callback")
def google_callback():
    code = request.args.get("code")
    state = request.args.get("state", "")
    error = request.args.get("error")

    if error:
        return redirect(f"{FRONTEND_CALLBACK}?provider=google_drive&status=error&reason={error}")

    session_data = session.pop(f"oauth_state_{state}", None)
    if not session_data or not code:
        return redirect(f"{FRONTEND_CALLBACK}?provider=google_drive&status=error&reason=invalid_state")

    # Exchange authorization code for tokens
    import httpx

    token_resp = httpx.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": os.getenv("GOOGLE_OAUTH_CLIENT_ID", ""),
            "client_secret": os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", ""),
            "redirect_uri": _google_callback_uri(),
            "grant_type": "authorization_code",
        },
    )

    if token_resp.status_code != 200:
        return redirect(f"{FRONTEND_CALLBACK}?provider=google_drive&status=error&reason=token_exchange_failed")

    tokens = token_resp.json()
    user_id = session_data["user_id"]

    # TODO: Persist token mapping to database
    # e.g. upsert into `provider_connections` table:
    #   { user_id, provider: "google_drive", access_token, refresh_token, expires_at }
    _  = (user_id, tokens)  # noqa: F841

    return redirect(f"{FRONTEND_CALLBACK}?provider=google_drive&status=success")


def _google_callback_uri() -> str:
    return os.getenv(
        "GOOGLE_OAUTH_REDIRECT_URI",
        "http://localhost:5001/api/auth/google/callback",
    )


# ──────────────────────────── Microsoft OneDrive ────────────────────────────


@oauth_bp.route("/microsoft/authorize")
def microsoft_authorize():
    user_id = request.args.get("user_id")
    if not user_id:
        return {"error": "user_id is required"}, 400

    client_id = os.getenv("MICROSOFT_OAUTH_CLIENT_ID", "")
    if not client_id:
        return {"error": "MICROSOFT_OAUTH_CLIENT_ID not configured"}, 500

    state = secrets.token_urlsafe(32)
    session[f"oauth_state_{state}"] = {
        "user_id": user_id,
        "provider": "onedrive",
    }

    params = {
        "client_id": client_id,
        "redirect_uri": _microsoft_callback_uri(),
        "response_type": "code",
        "scope": "Files.Read.All offline_access",
        "state": state,
    }
    return redirect(
        f"https://login.microsoftonline.com/common/oauth2/v2.0/authorize?{urlencode(params)}"
    )


@oauth_bp.route("/microsoft/callback")
def microsoft_callback():
    code = request.args.get("code")
    state = request.args.get("state", "")
    error = request.args.get("error")

    if error:
        return redirect(f"{FRONTEND_CALLBACK}?provider=onedrive&status=error&reason={error}")

    session_data = session.pop(f"oauth_state_{state}", None)
    if not session_data or not code:
        return redirect(f"{FRONTEND_CALLBACK}?provider=onedrive&status=error&reason=invalid_state")

    import httpx

    token_resp = httpx.post(
        "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        data={
            "code": code,
            "client_id": os.getenv("MICROSOFT_OAUTH_CLIENT_ID", ""),
            "client_secret": os.getenv("MICROSOFT_OAUTH_CLIENT_SECRET", ""),
            "redirect_uri": _microsoft_callback_uri(),
            "grant_type": "authorization_code",
        },
    )

    if token_resp.status_code != 200:
        return redirect(f"{FRONTEND_CALLBACK}?provider=onedrive&status=error&reason=token_exchange_failed")

    tokens = token_resp.json()
    user_id = session_data["user_id"]

    # TODO: Persist token mapping to database
    _ = (user_id, tokens)  # noqa: F841

    access_token = tokens.get("access_token", "")
    expires_in = tokens.get("expires_in", 3600)
    return redirect(f"{FRONTEND_CALLBACK}?provider=onedrive&status=success&access_token={access_token}&expires_in={expires_in}")


def _microsoft_callback_uri() -> str:
    return os.getenv(
        "MICROSOFT_OAUTH_REDIRECT_URI",
        "http://localhost:5001/api/auth/microsoft/callback",
    )
