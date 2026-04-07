"""
TokenManager — persist, retrieve, and refresh OAuth tokens via Supabase.

Table schema expected in Supabase (`provider_connections`):
    user_id        text  PK (composite)
    provider       text  PK (composite)  — "google_drive" | "onedrive"
    access_token   text
    refresh_token  text  nullable
    expires_at     timestamptz
    created_at     timestamptz  default now()
    updated_at     timestamptz  default now()
"""

import os
from datetime import datetime, timezone, timedelta
from typing import Optional

import httpx
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client, Client

_repo_root = Path(__file__).resolve().parent.parent.parent
load_dotenv(_repo_root / ".env", override=False)
load_dotenv(_repo_root / ".env.local", override=True)

TABLE = "provider_connections"


class TokenManager:
    def __init__(self, supabase_client: Optional[Client] = None):
        if supabase_client:
            self._sb = supabase_client
        else:
            url = os.getenv("SUPABASE_URL", "")
            key = os.getenv("SUPABASE_KEY", "")
            self._sb = create_client(url, key)

    def save_token(
        self,
        user_id: str,
        provider: str,
        tokens: dict,
    ) -> None:
        expires_in = tokens.get("expires_in", 3600)
        expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
        ).isoformat()

        row = {
            "user_id": user_id,
            "provider": provider,
            "access_token": tokens["access_token"],
            "refresh_token": tokens.get("refresh_token"),
            "expires_at": expires_at,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self._sb.table(TABLE).upsert(row, on_conflict="user_id,provider").execute()

    def get_token(self, user_id: str, provider: str) -> Optional[str]:
        resp = (
            self._sb.table(TABLE)
            .select("access_token, refresh_token, expires_at")
            .eq("user_id", user_id)
            .eq("provider", provider)
            .maybe_single()
            .execute()
        )
        if not resp.data:
            return None

        expires_at = datetime.fromisoformat(resp.data["expires_at"])
        if expires_at < datetime.now(timezone.utc):
            return self.refresh_if_expired(user_id, provider)

        return resp.data["access_token"]

    def refresh_if_expired(self, user_id: str, provider: str) -> Optional[str]:
        resp = (
            self._sb.table(TABLE)
            .select("refresh_token")
            .eq("user_id", user_id)
            .eq("provider", provider)
            .maybe_single()
            .execute()
        )
        if not resp.data or not resp.data.get("refresh_token"):
            return None

        refresh_token = resp.data["refresh_token"]

        if provider == "onedrive":
            new_tokens = self._refresh_microsoft(refresh_token)
        elif provider == "google_drive":
            new_tokens = self._refresh_google(refresh_token)
        else:
            return None

        if not new_tokens:
            return None

        new_tokens.setdefault("refresh_token", refresh_token)
        self.save_token(user_id, provider, new_tokens)
        return new_tokens["access_token"]

    @staticmethod
    def _refresh_microsoft(refresh_token: str) -> Optional[dict]:
        resp = httpx.post(
            "https://login.microsoftonline.com/common/oauth2/v2.0/token",
            data={
                "client_id": os.getenv("MICROSOFT_OAUTH_CLIENT_ID", ""),
                "client_secret": os.getenv("MICROSOFT_OAUTH_CLIENT_SECRET", ""),
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
                "scope": "Files.ReadWrite offline_access",
            },
        )
        return resp.json() if resp.status_code == 200 else None

    @staticmethod
    def _refresh_google(refresh_token: str) -> Optional[dict]:
        resp = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": os.getenv("GOOGLE_OAUTH_CLIENT_ID", ""),
                "client_secret": os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", ""),
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        return resp.json() if resp.status_code == 200 else None
