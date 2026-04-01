"""Node: detect_language — identify the language of the user's input.

Uses the shared language service to classify input as English,
Simplified Chinese, or Traditional Chinese so downstream nodes
(intent router, LLM prompt) can adapt.
"""

from __future__ import annotations

import importlib.util
import logging
import re
import sys
from pathlib import Path
from typing import Callable

from core.graph.state import VoiceState

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy loader for the main backend's ``get_response_language`` function.
#
# The voice-agent has its own ``core`` package, so a normal
# ``from core.services.language import …`` would resolve to the wrong
# package.  We use ``importlib`` to load by file path *on first call*
# (not at module-import time) so that:
#   1. The name-collision is avoided.
#   2. Tests can mock ``get_response_language`` on this module without
#      needing the main backend's transitive dependencies installed.
# ---------------------------------------------------------------------------
_LANGUAGE_MODULE_PATH = (
    Path(__file__).resolve().parents[5] / "core" / "services" / "language.py"
)

_get_response_language: Callable[[str], str] | None = None


def _load_get_response_language() -> Callable[[str], str]:
    """Import ``get_response_language`` from the main backend on first use."""
    global _get_response_language  # noqa: PLW0603
    if _get_response_language is None:
        # Ensure the main backend root is on sys.path so transitive
        # imports inside language.py (e.g. util_services) resolve.
        backend_root = str(_LANGUAGE_MODULE_PATH.parents[2])
        if backend_root not in sys.path:
            sys.path.insert(0, backend_root)

        spec = importlib.util.spec_from_file_location(
            "backend_core_services_language", _LANGUAGE_MODULE_PATH
        )
        mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        _get_response_language = mod.get_response_language
    return _get_response_language


async def detect_language(state: VoiceState) -> dict:
    """Detect the language of user_input and set detected_language."""
    user_input = state["user_input"].strip()

    if not user_input:
        return {"detected_language": "english"}

    # Fast path: no CJK characters -> English
    if not re.search(r"[\u4e00-\u9fff]", user_input):
        logger.debug("detect_language: no CJK chars -> english")
        return {"detected_language": "english"}

    get_lang = _load_get_response_language()
    language = get_lang(user_input)
    logger.debug("detect_language: detected %s", language)
    return {"detected_language": language}
