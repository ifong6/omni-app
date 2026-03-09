"""
OneDriveClient — interact with OneDrive / SharePoint via Microsoft Graph API.

Supports downloading, uploading, folder creation, and deletion.
Uses persisted OAuth tokens (via TokenManager) so the backend can operate
without forwarding raw tokens from the browser.
"""

import logging
import tempfile
from pathlib import Path
from typing import Optional

import httpx

from util_services.token_manager import TokenManager

GRAPH_BASE = "https://graph.microsoft.com/v1.0"


class OneDriveClient:
    def __init__(self, token_manager: Optional[TokenManager] = None):
        self._tm = token_manager or TokenManager()

    def _get_access_token(self, user_id: str) -> str:
        if not user_id or not user_id.strip():
            raise PermissionError("user_id is required for OneDrive operations.")
        token = self._tm.get_token(user_id, "onedrive")
        if not token:
            raise PermissionError(
                f"No valid OneDrive token for user {user_id}. "
                "Re-authenticate via /api/auth/microsoft/authorize."
            )
        return token

    def download(self, file_url: str, access_token: str) -> bytes:
        """Download raw bytes from a Graph API download URL or item content endpoint."""
        is_preauth = "download.aspx" in file_url or "tempauth=" in file_url
        if not is_preauth and "/content" not in file_url:
            file_url = f"{file_url}/content"

        headers = {} if is_preauth else {"Authorization": f"Bearer {access_token}"}
        resp = httpx.get(
            file_url,
            headers=headers,
            follow_redirects=True,
            timeout=120,
        )
        resp.raise_for_status()
        return resp.content

    def find_by_name(
        self,
        query: str,
        access_token: str,
        folder_path: str = "/",
    ) -> list[dict]:
        """
        List files in a OneDrive folder and return those whose stem
        (name without extension) matches `query` case-insensitively.
        Falls back to substring match if no exact stem match is found.
        """
        query_lower = query.strip().lower()
        if folder_path == "/":
            url = f"{GRAPH_BASE}/me/drive/root/children"
        else:
            url = f"{GRAPH_BASE}/me/drive/root:{folder_path}:/children"

        resp = httpx.get(
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            params={"$top": "200"},
            timeout=30,
        )
        resp.raise_for_status()
        items = resp.json().get("value", [])

        def _item_dict(item: dict) -> dict:
            return {
                "id": item["id"],
                "name": item["name"],
                "size": item.get("size", 0),
                "webUrl": item.get("webUrl", ""),
                "downloadUrl": item.get("@microsoft.graph.downloadUrl", ""),
            }

        exact = [
            _item_dict(i) for i in items
            if Path(i["name"]).stem.lower() == query_lower and "file" in i
        ]
        if exact:
            return exact

        return [
            _item_dict(i) for i in items
            if query_lower in i["name"].lower() and "file" in i
        ]

    def download_by_item_id(self, item_id: str, access_token: str) -> bytes:
        url = f"{GRAPH_BASE}/me/drive/items/{item_id}/content"
        resp = httpx.get(
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            follow_redirects=True,
            timeout=120,
        )
        resp.raise_for_status()
        return resp.content

    def download_to_temp(
        self,
        file_url: str,
        access_token: str,
        suffix: str = "",
    ) -> str:
        """Download a file and write it to a temporary path. Returns the path."""
        raw = self.download(file_url, access_token)
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        tmp.write(raw)
        tmp.close()
        return tmp.name

    def download_for_user(
        self,
        user_id: str,
        file_url: str,
        suffix: str = "",
    ) -> str:
        """High-level helper: resolve token automatically, download to temp file."""
        access_token = self._get_access_token(user_id)
        return self.download_to_temp(file_url, access_token, suffix=suffix)

    # ── Upload / Folder / Delete ──────────────────────────────────────

    def ensure_folder_exists(self, folder_path: str, access_token: str) -> dict:
        """
        Create a folder hierarchy in OneDrive if it doesn't already exist.

        Args:
            folder_path: e.g. "/templates/quotation"
            access_token: OAuth bearer token

        Returns:
            dict with folder metadata from the final (leaf) segment.
        """
        logger = logging.getLogger(__name__)
        parts = [p for p in folder_path.strip("/").split("/") if p]
        current_path = ""
        result = {}

        for part in parts:
            parent_url = (
                f"{GRAPH_BASE}/me/drive/root/children"
                if not current_path
                else f"{GRAPH_BASE}/me/drive/root:/{current_path}:/children"
            )
            resp = httpx.post(
                parent_url,
                headers={"Authorization": f"Bearer {access_token}"},
                json={
                    "name": part,
                    "folder": {},
                    "@microsoft.graph.conflictBehavior": "replace",
                },
                timeout=30,
            )
            if resp.status_code in (200, 201):
                result = resp.json()
            elif resp.status_code == 409:
                # Folder already exists — not an error
                logger.debug("Folder segment '%s' already exists, skipping.", part)
            else:
                resp.raise_for_status()

            current_path = f"{current_path}/{part}" if current_path else part

        return result

    def upload_file(
        self,
        file_path: str,
        content: bytes,
        access_token: str,
        content_type: str = "application/octet-stream",
    ) -> dict:
        """
        Upload (or overwrite) a file to OneDrive using the simple-upload API (< 4 MB).

        If the parent folder doesn't exist, it is created automatically and
        the upload is retried once.

        Args:
            file_path: Full path including filename, e.g. "/templates/quotation/abc.html"
            content: Raw bytes to upload
            access_token: OAuth bearer token
            content_type: MIME Content-Type header

        Returns:
            dict with file metadata (id, name, webUrl, size).
        """
        clean = file_path.strip("/")
        url = f"{GRAPH_BASE}/me/drive/root:/{clean}:/content"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": content_type,
        }

        resp = httpx.put(url, headers=headers, content=content, timeout=120)

        # Parent folder missing → create it and retry once
        if resp.status_code == 404:
            parent = Path(clean).parent
            if parent != Path("."):
                self.ensure_folder_exists(f"/{parent}", access_token)
                resp = httpx.put(url, headers=headers, content=content, timeout=120)

        resp.raise_for_status()
        data = resp.json()
        return {
            "id": data["id"],
            "name": data["name"],
            "webUrl": data.get("webUrl", ""),
            "size": data.get("size", 0),
        }

    def upload_for_user(
        self,
        user_id: str,
        file_path: str,
        content: bytes,
        content_type: str = "application/octet-stream",
    ) -> dict:
        """High-level helper: resolve token automatically, upload file."""
        access_token = self._get_access_token(user_id)
        return self.upload_file(file_path, content, access_token, content_type)

    def download_by_path(self, file_path: str, access_token: str) -> bytes:
        """Download a file from OneDrive by its path."""
        clean = file_path.strip("/")
        url = f"{GRAPH_BASE}/me/drive/root:/{clean}:/content"
        resp = httpx.get(
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            follow_redirects=True,
            timeout=120,
        )
        resp.raise_for_status()
        return resp.content

    def download_path_for_user(self, user_id: str, file_path: str) -> bytes:
        """High-level helper: resolve token automatically, download by path."""
        access_token = self._get_access_token(user_id)
        return self.download_by_path(file_path, access_token)

    def delete_file(self, file_path: str, access_token: str) -> bool:
        """
        Delete a file from OneDrive by path.

        Returns True if deleted or already gone.
        """
        clean = file_path.strip("/")
        url = f"{GRAPH_BASE}/me/drive/root:/{clean}"
        resp = httpx.delete(
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=30,
        )
        if resp.status_code in (204, 404):
            return True
        resp.raise_for_status()
        return True

    def delete_for_user(self, user_id: str, file_path: str) -> bool:
        """High-level helper: resolve token automatically, delete file."""
        access_token = self._get_access_token(user_id)
        return self.delete_file(file_path, access_token)
