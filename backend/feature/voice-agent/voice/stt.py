"""Speech-to-text layer with local and hosted Whisper backends.

Usage::

    from voice.stt import WhisperSTT

    stt = WhisperSTT()
    text = await stt.transcribe(audio_bytes, filename="utterance.webm")
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import os
from pathlib import Path

import httpx
from openai import AsyncOpenAI

from config.settings import (
    LOCAL_WHISPER_COMPUTE_TYPE,
    LOCAL_WHISPER_DEVICE,
    LOCAL_WHISPER_MODEL,
    OPENAI_WHISPER_MODEL,
    OPENROUTER_API_KEY,
    OPENROUTER_BASE_URL,
    OPENROUTER_WHISPER_MODEL,
    STT_PROVIDER,
    WHISPER_LANGUAGE,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# STT backends
# ---------------------------------------------------------------------------


def _normalize_provider(provider: str) -> str:
    """Accept a few provider aliases and normalize them."""
    normalized = provider.strip().lower().replace("_", "-")
    aliases = {
        "whisper": "local",
        "faster-whisper": "local",
        "local-whisper": "local",
        "openai-whisper": "openai",
        "whisper-api": "openai",
        "open-router": "openrouter",
        "router": "openrouter",
    }
    return aliases.get(normalized, normalized)


def _format_openrouter_error(exc: httpx.HTTPStatusError) -> str:
    """Extract a readable message from an OpenRouter error response.

    OpenRouter (like OpenAI) returns JSON error bodies shaped roughly like
    ``{"error": {"message": ..., "type": ..., "code": ...}}`` on failure, but
    we defensively fall back to raw text in case the body isn't JSON or
    doesn't match that shape (e.g. an upstream gateway/proxy error page).
    """
    response = exc.response
    status = response.status_code if response is not None else "unknown"
    detail = ""

    if response is not None:
        try:
            payload = response.json()
            if isinstance(payload, dict):
                error = payload.get("error")
                if isinstance(error, dict):
                    detail = str(error.get("message") or error)
                else:
                    detail = str(payload.get("detail") or payload.get("message") or payload)
            else:
                detail = str(payload)
        except Exception:
            detail = response.text[:400]

    if detail:
        return f"OpenRouter transcription failed (HTTP {status}): {detail}"
    return f"OpenRouter transcription failed (HTTP {status})."


class OpenAIWhisperSTT:
    """Speech-to-text via any OpenAI-compatible ``/audio/transcriptions`` API.

    Works with OpenAI itself or a compatible gateway (e.g. OpenRouter) by
    passing an explicit ``api_key`` / ``base_url``.
    """

    def __init__(
        self,
        model: str = OPENAI_WHISPER_MODEL,
        language: str | None = WHISPER_LANGUAGE,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError(
                "OPENAI_API_KEY is required when STT_PROVIDER=openai. "
                "Set STT_PROVIDER=local to use the open-source local Whisper backend, "
                "or STT_PROVIDER=openrouter to use OpenRouter."
            )

        base_url = base_url or os.getenv("OPENAI_BASE_URL")
        if base_url:
            self._client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        else:
            self._client = AsyncOpenAI(api_key=api_key)
        self._model = model
        self._language = language

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "utterance.wav",
    ) -> str:
        """Send audio bytes to the Whisper API and return the transcribed text."""
        audio_file = io.BytesIO(audio_bytes)
        audio_file.name = filename

        kwargs: dict = {"model": self._model, "file": audio_file}
        if self._language:
            kwargs["language"] = self._language

        response = await self._client.audio.transcriptions.create(**kwargs)
        text = response.text.strip()
        logger.info("OpenAI Whisper transcription: %s", text)
        return text


_OPENROUTER_TIMEOUT_SECONDS = 70.0  # OpenRouter's documented upstream cap is ~60s; pad for safety.
_OPENROUTER_TRANSCRIPTIONS_PATH = "/audio/transcriptions"


class OpenRouterWhisperSTT:
    """Speech-to-text via OpenRouter's base64 JSON ``/audio/transcriptions`` endpoint.

    OpenRouter documents a base64-JSON request format (distinct from the
    OpenAI SDK's multipart upload) for this endpoint; we speak that format
    directly with httpx rather than going through the OpenAI SDK.
    """

    def __init__(
        self,
        model: str = OPENROUTER_WHISPER_MODEL,
        language: str | None = WHISPER_LANGUAGE,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        api_key = api_key or OPENROUTER_API_KEY
        if not api_key:
            raise ValueError(
                "OPENROUTER_API_KEY is required when STT_PROVIDER=openrouter. "
                "Set STT_PROVIDER=local to use the open-source local Whisper backend, "
                "or STT_PROVIDER=openai to use the OpenAI API."
            )

        self._api_key = api_key
        self._base_url = (base_url or OPENROUTER_BASE_URL).rstrip("/")
        self._model = model
        self._language = language

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "utterance.wav",
    ) -> str:
        """Send audio bytes to OpenRouter as base64 JSON and return the transcribed text."""
        audio_format = Path(filename).suffix.lstrip(".").lower() or "wav"
        encoded_audio = base64.b64encode(audio_bytes).decode("ascii")

        payload: dict = {
            "model": self._model,
            "input_audio": {"data": encoded_audio, "format": audio_format},
        }
        if self._language:
            payload["language"] = self._language

        url = f"{self._base_url}{_OPENROUTER_TRANSCRIPTIONS_PATH}"
        headers = {"Authorization": f"Bearer {self._api_key}"}

        try:
            async with httpx.AsyncClient(timeout=_OPENROUTER_TIMEOUT_SECONDS) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            if exc.response is not None and exc.response.status_code < 500:
                raise ValueError(_format_openrouter_error(exc)) from exc
            raise Exception(_format_openrouter_error(exc)) from exc
        except httpx.TimeoutException as exc:
            raise Exception(
                "OpenRouter transcription request timed out. The audio may be too "
                "long, or the upstream provider is slow; please try again."
            ) from exc
        except httpx.HTTPError as exc:
            raise Exception(f"Failed to reach OpenRouter for transcription: {exc}") from exc

        text = (data or {}).get("text", "")
        text = str(text).strip()
        logger.info("OpenRouter Whisper transcription: %s", text)
        return text


class LocalWhisperSTT:
    """Speech-to-text via the local open-source ``faster-whisper`` backend."""

    def __init__(
        self,
        model: str = LOCAL_WHISPER_MODEL,
        language: str | None = WHISPER_LANGUAGE,
        device: str = LOCAL_WHISPER_DEVICE,
        compute_type: str = LOCAL_WHISPER_COMPUTE_TYPE,
    ) -> None:
        try:
            from faster_whisper import WhisperModel  # pyright: ignore[reportMissingImports]
        except ImportError as exc:
            raise ValueError(
                "Local Whisper requires the `faster-whisper` package. "
                "Install the voice-agent dependencies and keep STT_PROVIDER=local."
            ) from exc

        # Prefer CPU for local testing; users can opt into CUDA explicitly later.
        resolved_device = "cpu" if device.strip().lower() == "auto" else device

        self._language = language
        self._model_name = model
        try:
            self._model = WhisperModel(
                model,
                device=resolved_device,
                compute_type=compute_type,
            )
        except Exception as exc:
            if "cublas64_12.dll" in str(exc):
                raise ValueError(
                    "Local Whisper tried to use CUDA, but the required NVIDIA runtime "
                    "libraries were not found. Set LOCAL_WHISPER_DEVICE=cpu for local "
                    "testing, or install CUDA/cuBLAS and set LOCAL_WHISPER_DEVICE=cuda."
                ) from exc
            raise

    def _transcribe_sync(self, audio_bytes: bytes, filename: str) -> str:
        audio_file = io.BytesIO(audio_bytes)
        audio_file.name = filename

        segments, _ = self._model.transcribe(
            audio_file,
            language=self._language,
            vad_filter=True,
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        logger.info("Local Whisper transcription (%s): %s", self._model_name, text)
        return text

    async def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "utterance.wav",
    ) -> str:
        """Run local Whisper transcription in a worker thread."""
        return await asyncio.to_thread(self._transcribe_sync, audio_bytes, filename)


class WhisperSTT:
    """Factory returning the configured STT backend implementation.

    Args:
        provider: ``local`` for open-source Whisper, ``openai`` for the OpenAI
                  API, or ``openrouter`` for OpenRouter's hosted Whisper.
        model: Provider-specific model name (optional override).
        language: ISO-639-1 language hint (e.g. ``"en"``). ``None`` for
                  auto-detect.
    """

    def __new__(
        cls,
        provider: str = STT_PROVIDER,
        model: str | None = None,
        language: str | None = WHISPER_LANGUAGE,
    ) -> OpenAIWhisperSTT | LocalWhisperSTT | OpenRouterWhisperSTT:
        normalized_provider = _normalize_provider(provider)

        if normalized_provider == "local":
            return LocalWhisperSTT(model=model or LOCAL_WHISPER_MODEL, language=language)
        if normalized_provider == "openai":
            return OpenAIWhisperSTT(model=model or OPENAI_WHISPER_MODEL, language=language)
        if normalized_provider == "openrouter":
            return OpenRouterWhisperSTT(
                model=model or OPENROUTER_WHISPER_MODEL,
                language=language,
                api_key=OPENROUTER_API_KEY,
                base_url=OPENROUTER_BASE_URL,
            )

        raise ValueError(
            f"Unsupported STT_PROVIDER={provider!r}. "
            "Supported values are 'local', 'openai' and 'openrouter'."
        )
