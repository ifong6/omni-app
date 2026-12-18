"""Speech-to-text for the iOS chat bar's dictation (POST /agent/transcribe).

The app records the user's voice (16 kHz mono WAV) and sends it here; this is
the only dictation path (no on-device recognizer).

Environment:
  OPENROUTER_API_KEY    required
  OPENROUTER_BASE_URL   default https://openrouter.ai/api/v1
  DICTATION_STT_MODEL   default qwen/qwen3-asr-1.7b (any OpenRouter
                        /audio/transcriptions model, e.g. openai/whisper-large-v3)
  DICTATION_STT_LANGUAGE  optional language hint (e.g. "yue"); unset = auto-detect.
                        Tested on Cantonese: "yue" gave the same text as auto, so
                        auto is the default. Don't use "zh" — it may push
                        Cantonese toward Mandarin wording.

Qwen3-ASR auto-detects the language (incl. Cantonese) and ignores a language
hint, but writes Chinese in Simplified characters. The app's speech locale
decides the script: zh-HK / zh-MO / yue -> Hong Kong Traditional, zh-TW ->
Taiwan Traditional (OpenCC, when installed), everything else is left as is.
"""

from __future__ import annotations

import base64
import logging
import os
import re
import time
from functools import lru_cache
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

_DEFAULT_MODEL = "qwen/qwen3-asr-1.7b"
_TIMEOUT_SECONDS = 70.0  # OpenRouter caps upstream at ~60 s; pad for safety.


class TranscriptionError(Exception):
    """User-presentable transcription failure."""


def transcribe(audio: bytes, filename: str = "dictation.wav", locale: str | None = None) -> str:
    """Audio bytes -> text (OpenRouter), in the script of the app's speech locale."""
    if not audio:
        raise TranscriptionError("No audio was recorded.")
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise TranscriptionError("OPENROUTER_API_KEY is not set on the server.")
    base_url = (os.getenv("OPENROUTER_BASE_URL") or "https://openrouter.ai/api/v1").rstrip("/")
    model = os.getenv("DICTATION_STT_MODEL") or _DEFAULT_MODEL
    payload = {
        "model": model,
        "input_audio": {
            "data": base64.b64encode(audio).decode("ascii"),
            "format": Path(filename).suffix.lstrip(".").lower() or "wav",
        },
    }
    hint = (os.getenv("DICTATION_STT_LANGUAGE") or "").strip() or None
    if hint:
        payload["language"] = hint
    started = time.perf_counter()
    try:
        response = httpx.post(
            f"{base_url}/audio/transcriptions",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
            timeout=_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise TranscriptionError("Transcription timed out — try a shorter recording.") from exc
    except httpx.HTTPStatusError as exc:
        raise TranscriptionError(f"Transcription failed ({exc.response.status_code}): {_error_text(exc.response)}") from exc
    except httpx.HTTPError as exc:
        raise TranscriptionError(f"Couldn't reach the transcription service: {exc}") from exc

    body = response.json() or {}
    raw = str(body.get("text") or "").strip()
    text = _to_locale_script(raw, locale)
    usage = body.get("usage") or {}
    # OpenRouter returns no detected language, so it is inferred from the text.
    print(
        f"[stt] model={model} locale={locale or '-'} hint={hint or 'auto'} "
        f"detected={detect_language(raw)} script={_opencc_config(locale) or 'as-is'} "
        f"audio={usage.get('seconds', '?')}s took={time.perf_counter() - started:.1f}s "
        f"cost=${usage.get('cost', '?')} gen={response.headers.get('x-generation-id', '-')} "
        f"text={text[:80]!r}",
        flush=True,
    )
    return text


# Characters (and particles) used in written Cantonese but not standard Chinese.
_CANTONESE = re.compile(r"[嘅咗唔喺哋嚟冇佢啲嗰乜嘢咁噉嘞喎囉啩咩畀攞睇揾搵]")
_CJK = re.compile(r"[\u3400-\u9fff]")
_LATIN = re.compile(r"[A-Za-z]")


def detect_language(text: str) -> str:
    """Best-effort language of a transcript: cantonese / chinese / english /
    mixed (Chinese + English) / unknown. Based on the characters only."""
    cjk, latin = len(_CJK.findall(text)), len(_LATIN.findall(text))
    if not cjk and not latin:
        return "unknown"
    if cjk and _CANTONESE.search(text):
        base = "cantonese"
    elif cjk:
        base = "chinese"
    else:
        return "english"
    return f"{base}+english" if latin >= 3 else base


# --------------------------------------------------------------------------
# Script (Simplified -> Traditional) for the app's speech locale
# --------------------------------------------------------------------------

def _opencc_config(locale: str | None) -> str | None:
    loc = (locale or "").lower().replace("_", "-")
    if loc.startswith("yue") or loc in ("zh-hk", "zh-mo") or loc.startswith("zh-hant-hk"):
        return "s2hk"
    if loc in ("zh-tw",) or loc.startswith("zh-hant"):
        return "s2tw"
    return None


@lru_cache(maxsize=4)
def _converter(config: str):
    try:
        from opencc import OpenCC  # opencc-python-reimplemented
    except ImportError:
        logger.warning("opencc not installed — dictation stays in Simplified characters "
                       "(pip install opencc-python-reimplemented)")
        return None
    return OpenCC(config)


def _to_locale_script(text: str, locale: str | None) -> str:
    config = _opencc_config(locale)
    if not text or not config:
        return text
    converter = _converter(config)
    return converter.convert(text) if converter else text


def _error_text(response: httpx.Response) -> str:
    try:
        body = response.json()
        err = body.get("error") if isinstance(body, dict) else None
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])
        if isinstance(err, str):
            return err
    except ValueError:
        pass
    return (response.text or "")[:200]
