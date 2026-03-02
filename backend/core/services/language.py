import re
from functools import lru_cache
from typing import Literal
from pydantic import BaseModel, Field
from util_services.llm_wrapper import invoke_llm


def get_language_instruction(text: str) -> str:
    """Return a strict single-language instruction based on user input.

    Heuristic:
      - If contains Chinese characters -> Chinese-only response
      - Else -> English-only response
    """
    if re.search(r"[\u4e00-\u9fff]", text or ""):
        return "CRITICAL: The user is speaking Chinese. You MUST reply ONLY in Chinese. Do not use English."
    return "CRITICAL: The user is speaking English. You MUST reply ONLY in English. Do not use Chinese."


def get_response_language(text: str) -> str:
    """Infer desired response language variant from user input.

    Returns:
      - "english"
      - "traditional_chinese"
      - "simplified_chinese"
    """
    value = (text or "").strip()
    lowered = value.lower()

    # Explicit language preference overrides script heuristics.
    if any(token in lowered for token in ["traditional chinese", "traditional", "繁體中文", "繁體", "正體中文", "正體"]):
        return "traditional_chinese"
    if any(token in lowered for token in ["simplified chinese", "simplified", "简体中文", "简体"]):
        return "simplified_chinese"
    if "english" in lowered:
        return "english"

    return _classify_language_with_llm(value)


def get_knowledge_language_instruction(language: str) -> str:
    """Return strict output-language instruction for the knowledge engine."""
    if language == "traditional_chinese":
        return (
            "CRITICAL: Reply ONLY in Traditional Chinese (繁體中文). "
            "Do not use Simplified Chinese or English unless quoting fixed product terms."
        )
    if language == "simplified_chinese":
        return (
            "CRITICAL: Reply ONLY in Simplified Chinese (简体中文). "
            "Do not use Traditional Chinese or English unless quoting fixed product terms."
        )
    return "CRITICAL: Reply ONLY in English. Do not use Chinese."


class LanguageClassifierOutput(BaseModel):
    language: Literal["english", "traditional_chinese", "simplified_chinese"] = Field(
        description="Detected preferred response language variant."
    )


LANGUAGE_CLASSIFIER_PROMPT = """
Classify the preferred response language for this user message.

Return one of:
- english
- traditional_chinese
- simplified_chinese

Rules:
1) If user explicitly asks for a variant, follow that.
2) If Chinese script is used, infer script preference from characters and phrasing.
3) If unclear, choose the most likely language the user expects for the reply.

User message:
{user_text}
"""


def _heuristic_language_fallback(text: str) -> str:
    traditional_markers = set("體繁龍醫學說會業為開關臺萬與應這還邊門請個裡經麼設製項紹誌據")
    simplified_markers = set("体繁龙医学说会业为开关台万与应这还边门请个里经么设制项绍志据")
    trad_hits = sum(1 for ch in text if ch in traditional_markers)
    simp_hits = sum(1 for ch in text if ch in simplified_markers)
    if trad_hits > simp_hits and trad_hits > 0:
        return "traditional_chinese"
    if simp_hits > trad_hits and simp_hits > 0:
        return "simplified_chinese"
    return "simplified_chinese" if re.search(r"[\u4e00-\u9fff]", text) else "english"


@lru_cache(maxsize=512)
def _classify_language_with_llm(text: str) -> str:
    try:
        response = invoke_llm(
            LANGUAGE_CLASSIFIER_PROMPT.format(user_text=text),
            LanguageClassifierOutput,
        )
        return response.language
    except Exception:
        return _heuristic_language_fallback(text)
