"""
OneDriveClient — download files from OneDrive / SharePoint via Microsoft Graph API.

Uses persisted OAuth tokens (via TokenManager) so the backend can fetch files
without forwarding raw tokens from the browser.
"""

import tempfile
from pathlib import Path
from typing import Optional

import httpx

from helperserivces.token_manager import TokenManager

GRAPH_BASE = "https://graph.microsoft.com/v1.0"


class OneDriveClient:
    def __init__(self, token_manager: Optional[TokenManager] = None):
        self._tm = token_manager or TokenManager()

    def _get_access_token(self, user_id: str) -> str:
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
