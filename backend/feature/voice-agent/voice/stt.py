"""Speech-to-text layer with local and hosted Whisper backends.

Usage::

    from voice.stt import WhisperSTT

    stt = WhisperSTT()
    text = await stt.transcribe(audio_bytes, filename="utterance.webm")
"""

from __future__ import annotations

import asyncio
import io
import logging
import os

from openai import AsyncOpenAI

from config.settings import (
    LOCAL_WHISPER_COMPUTE_TYPE,
    LOCAL_WHISPER_DEVICE,
    LOCAL_WHISPER_MODEL,
    OPENAI_WHISPER_MODEL,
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
    }
    return aliases.get(normalized, normalized)


class OpenAIWhisperSTT:
    """Speech-to-text via OpenAI's hosted Whisper API."""

    def __init__(
        self,
        model: str = OPENAI_WHISPER_MODEL,
        language: str | None = WHISPER_LANGUAGE,
    ) -> None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError(
                "OPENAI_API_KEY is required when STT_PROVIDER=openai. "
                "Set STT_PROVIDER=local to use the open-source local Whisper backend."
            )

        client_kwargs = {"api_key": api_key}
        base_url = os.getenv("OPENAI_BASE_URL")
        if base_url:
            client_kwargs["base_url"] = base_url

        self._client = AsyncOpenAI(**client_kwargs)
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

        segments, _ = self._model.transcribe(audio_file, language=self._language)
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
        provider: ``local`` for open-source Whisper or ``openai`` for the API.
        model: Provider-specific model name (optional override).
        language: ISO-639-1 language hint (e.g. ``"en"``). ``None`` for
                  auto-detect.
    """

    def __new__(
        cls,
        provider: str = STT_PROVIDER,
        model: str | None = None,
        language: str | None = WHISPER_LANGUAGE,
    ) -> OpenAIWhisperSTT | LocalWhisperSTT:
        normalized_provider = _normalize_provider(provider)

        if normalized_provider == "local":
            return LocalWhisperSTT(model=model or LOCAL_WHISPER_MODEL, language=language)
        if normalized_provider == "openai":
            return OpenAIWhisperSTT(model=model or OPENAI_WHISPER_MODEL, language=language)

        raise ValueError(
            f"Unsupported STT_PROVIDER={provider!r}. Supported values are 'local' and 'openai'."
        )
