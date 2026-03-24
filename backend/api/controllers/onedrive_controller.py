"""
OneDrive file-browsing & connection-status routes.

Endpoints:
  GET /api/onedrive/status?user_id=<uuid>   → { connected: bool }
  GET /api/onedrive/browse?user_id=<uuid>&path=/  → [Graph DriveItem …]
  GET /api/onedrive/file?user_id=<uuid>&path=<path>  → raw file content
"""

import logging

import httpx
from flask import Blueprint, request, jsonify, Response

from util_services.token_manager import TokenManager

onedrive_bp = Blueprint("onedrive", __name__, url_prefix="/api/onedrive")
logger = logging.getLogger(__name__)

_tm = TokenManager()

GRAPH_BASE = "https://graph.microsoft.com/v1.0"


@onedrive_bp.route("/status")
def onedrive_status():
    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    token = _tm.get_token(user_id, "onedrive")
    return jsonify({"connected": token is not None})


@onedrive_bp.route("/browse")
def onedrive_browse():
    user_id = request.args.get("user_id")
    path = request.args.get("path", "/")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400

    token = _tm.get_token(user_id, "onedrive")
    if not token:
        return jsonify({"error": "Not authenticated. Please connect OneDrive first."}), 401

    if path == "/":
        url = f"{GRAPH_BASE}/me/drive/root/children"
    else:
        clean = path.strip("/")
        url = f"{GRAPH_BASE}/me/drive/root:/{clean}:/children"

    try:
        resp = httpx.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            params={"$top": "200"},
            timeout=30,
        )
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status == 401:
            return jsonify({"error": "OneDrive token expired or revoked."}), 401
        logger.exception("Graph API error browsing path=%s", path)
        return jsonify({"error": f"Graph API error: {status}"}), 502
    except httpx.RequestError:
        logger.exception("Network error calling Graph API")
        return jsonify({"error": "Failed to reach Microsoft Graph API"}), 502

    items = resp.json().get("value", [])
    return jsonify(items)


@onedrive_bp.route("/file")
def onedrive_file():
    """Download a file from OneDrive by path and return its raw content."""
    user_id = request.args.get("user_id")
    path = request.args.get("path", "")
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400
    if not path:
        return jsonify({"error": "path is required"}), 400

    token = _tm.get_token(user_id, "onedrive")
    if not token:
        return jsonify({"error": "Not authenticated. Please connect OneDrive first."}), 401

    clean = path.strip("/")
    url = f"{GRAPH_BASE}/me/drive/root:/{clean}:/content"

    try:
        resp = httpx.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            follow_redirects=True,
            timeout=60,
        )
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status == 401:
            return jsonify({"error": "OneDrive token expired or revoked."}), 401
        if status == 404:
            return jsonify({"error": f"File not found: {clean}"}), 404
        logger.exception("Graph API error downloading path=%s", clean)
        return jsonify({"error": f"Graph API error: {status}"}), 502
    except httpx.RequestError:
        logger.exception("Network error calling Graph API")
        return jsonify({"error": "Failed to reach Microsoft Graph API"}), 502

    content_type = resp.headers.get("content-type", "application/octet-stream")
    return Response(resp.content, content_type=content_type)
