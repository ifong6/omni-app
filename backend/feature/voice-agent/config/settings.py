"""Centralised configuration — all tunables loaded from environment / ``.env``.

Every setting has a sensible default so the app can run without a ``.env``
file during development.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

def _load_env_files() -> None:
    """Load repo + backend + feature env files without overriding local settings."""
    feature_dir = Path(__file__).resolve().parents[1]
    backend_dir = feature_dir.parents[1]
    repo_root = feature_dir.parents[2]

    load_dotenv(repo_root / ".env", override=False)
    load_dotenv(repo_root / ".env.local", override=False)
    load_dotenv(backend_dir / ".env", override=False)
    load_dotenv(backend_dir / ".env.local", override=False)
    load_dotenv(feature_dir / ".env", override=False)
    load_dotenv(feature_dir / ".env.local", override=True)


_load_env_files()

# -- LLM ------------------------------------------------------------------
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "openrouter")  # "openrouter" | "openai" | "anthropic" | "google"
MODEL_NAME: str = os.getenv("MODEL_NAME", "gpt-4o")
TEMPERATURE: float = float(os.getenv("TEMPERATURE", "0.7"))

# -- Memory ----------------------------------------------------------------
MAX_MEMORY_MESSAGES: int = int(os.getenv("MAX_MEMORY_MESSAGES", "20"))

# -- Whisper STT -----------------------------------------------------------
STT_PROVIDER: str = os.getenv("STT_PROVIDER", "local")
OPENAI_WHISPER_MODEL: str = os.getenv("OPENAI_WHISPER_MODEL", "whisper-1")
LOCAL_WHISPER_MODEL: str = os.getenv("LOCAL_WHISPER_MODEL", "base")
WHISPER_LANGUAGE: str | None = os.getenv("WHISPER_LANGUAGE")  # None = auto-detect
LOCAL_WHISPER_DEVICE: str = os.getenv("LOCAL_WHISPER_DEVICE", "cpu")
LOCAL_WHISPER_COMPUTE_TYPE: str = os.getenv("LOCAL_WHISPER_COMPUTE_TYPE", "int8")

# -- Orchestrator ----------------------------------------------------------
VOICE_AGENT_ORCHESTRATOR_URL: str = os.getenv(
    "VOICE_AGENT_ORCHESTRATOR_URL",
    "http://127.0.0.1:8000/agent/agent-orchestrator",
)
