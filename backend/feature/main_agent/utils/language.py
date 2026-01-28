import re


def get_language_instruction(text: str) -> str:
    """Return a strict single-language instruction based on user input.

    Heuristic:
      - If contains Chinese characters -> Chinese-only response
      - Else -> English-only response
    """
    if re.search(r"[\u4e00-\u9fff]", text or ""):
        return "CRITICAL: The user is speaking Chinese. You MUST reply ONLY in Chinese. Do not use English."
    return "CRITICAL: The user is speaking English. You MUST reply ONLY in English. Do not use Chinese."
