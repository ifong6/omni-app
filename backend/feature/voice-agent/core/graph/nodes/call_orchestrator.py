"""Node: call_orchestrator - delegate task-like voice turns to the main API."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from langchain_core.messages import AIMessage

from config.settings import VOICE_AGENT_ORCHESTRATOR_URL
from core.graph.state import VoiceState

logger = logging.getLogger(__name__)

_TIMEOUT_SECONDS = 120.0


def _localized(lang: str, en: str, zh_cn: str, zh_tw: str) -> str:
    """Pick the right string variant based on detected_language."""
    if lang == "simplified_chinese":
        return zh_cn
    if lang == "traditional_chinese":
        return zh_tw
    return en


def _truncate(text: str, limit: int = 400) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return f"{text[:limit]}..."


def _format_http_status_error(exc: httpx.HTTPStatusError) -> str:
    response = exc.response
    status = response.status_code if response is not None else "unknown"
    detail = ""

    if response is not None:
        try:
            payload = response.json()
            if isinstance(payload, dict):
                detail = str(
                    payload.get("detail")
                    or payload.get("result")
                    or payload.get("message")
                    or payload
                )
            else:
                detail = str(payload)
        except Exception:
            detail = response.text

    detail = _truncate(detail)
    if detail:
        return f"Main orchestrator returned HTTP {status}: {detail}"
    return f"Main orchestrator returned HTTP {status}."


def _extract_response_text(data: dict[str, Any], lang: str = "english") -> str:
    """Normalize orchestrator payloads into a single displayable string."""
    status = data.get("status", "")
    result = data.get("result", "")

    if status == "fail":
        message = result if isinstance(result, str) else str(result)
        logger.error("Orchestrator returned fail: %s", message)
        return _localized(
            lang,
            f"I tried to process that but ran into an issue: {message}",
            f"处理时遇到了问题：{message}",
            f"處理時遇到了問題：{message}",
        )

    if status == "interrupt":
        if isinstance(result, dict):
            return str(result.get("messages") or result.get("message") or result)
        return str(result)

    if isinstance(result, dict):
        return str(result.get("messages") or result.get("message") or result)
    return str(result)


async def call_orchestrator(state: VoiceState) -> dict:
    """POST the turn to the orchestrator and wrap the reply as an AI message."""
    lang = state.get("detected_language", "english")

    payload: dict[str, Any] = {
        "message": state["user_input"],
        "session_id": state["session_id"],
    }
    if state.get("user_id"):
        payload["user_id"] = state["user_id"]

    attached_files = state.get("attached_files") or []
    if attached_files:
        payload["attached_files"] = attached_files

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.post(VOICE_AGENT_ORCHESTRATOR_URL, json=payload)
            response.raise_for_status()
            data = response.json()
    except httpx.ConnectError:
        logger.error("Cannot reach orchestrator at %s", VOICE_AGENT_ORCHESTRATOR_URL)
        message = _localized(
            lang,
            "I detected a task request but the main service is not available right now. "
            "Please try again or use the text chat.",
            "检测到任务请求，但主服务目前不可用。请稍后重试或使用文字聊天。",
            "偵測到任務請求，但主服務目前無法使用。請稍後重試或使用文字聊天。",
        )
        return {"messages": [AIMessage(content=message)]}
    except httpx.HTTPStatusError as exc:
        logger.exception("Orchestrator returned HTTP error")
        return {
            "messages": [AIMessage(content=_format_http_status_error(exc))]
        }
    except Exception as exc:
        logger.exception("Orchestrator call failed")
        message = _localized(
            lang,
            f"Something went wrong while processing your request: {exc}",
            f"处理您的请求时出现问题：{exc}",
            f"處理您的請求時發生問題：{exc}",
        )
        return {
            "messages": [AIMessage(content=message)]
        }

    result = {"messages": [AIMessage(content=_extract_response_text(data, lang))]}

    # Forward template_data if present in orchestrator response
    template_data = data.get("template_data")
    if template_data:
        result["template_data"] = template_data

    return result
