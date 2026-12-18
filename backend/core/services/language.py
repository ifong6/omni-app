"""Kept for the voice agent, which imports `get_language_instruction` from here.

Reply-language logic lives in util_services/language.py (omni-staged.yaml -> languages).
"""

from util_services import language


def get_language_instruction(text: str) -> str:
    """Strict reply-language instruction for a user message."""
    return language.instruction(language.resolve(text))


def get_response_language(text: str) -> str:
    """english | traditional_chinese | simplified_chinese for a user message."""
    return language.resolve(text)
