"""LLM factory - single source of truth for model instantiation.

Provides ``build_llm()`` for a bare model and ``get_llm_with_tools()``
for a cached model with tool bindings. Every module that needs an LLM
should import from here instead of constructing its own.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

from config.settings import LLM_PROVIDER, MODEL_NAME, TEMPERATURE
from tools.registry import get_tools

if TYPE_CHECKING:
    from langchain_google_genai import ChatGoogleGenerativeAI

BaseLLM = Any

_llm_with_tools: Any | None = None


def _normalize_provider(provider: str) -> str:
    """Accept common aliases for supported providers."""
    normalized = provider.strip().lower().replace("_", "-")
    aliases = {
        "gemini": "google",
        "google-genai": "google",
        "google-gemini": "google",
    }
    return aliases.get(normalized, normalized)


def _require_any_env(provider: str, *names: str) -> None:
    """Ensure at least one expected auth env var is configured."""
    if any(os.getenv(name, "").strip() for name in names):
        return

    env_list = " or ".join(names)
    raise ValueError(
        f"{env_list} is required when LLM_PROVIDER={provider}. "
        f"Add the missing credential or switch providers in your env config."
    )


def _get_google_chat_model() -> type["ChatGoogleGenerativeAI"]:
    """Import the Gemini chat model lazily so other providers stay optional."""
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except ImportError as exc:
        raise ValueError(
            "langchain-google-genai is required when LLM_PROVIDER=google. "
            "Install the dependency and restart the voice-agent server."
        ) from exc
    return ChatGoogleGenerativeAI


def build_llm(streaming: bool = True) -> BaseLLM:
    """Create the base LLM instance based on config."""
    provider = _normalize_provider(LLM_PROVIDER)
    if not MODEL_NAME:
        raise ValueError("No model configured for the voice agent. Set MODEL_NAME (or WORKFLOW_LLM_MODEL) in your env config.")

    if provider == "openrouter":
        _require_any_env("openrouter", "OPENROUTER_API_KEY")
        return ChatOpenAI(
            model=MODEL_NAME,
            temperature=TEMPERATURE,
            streaming=streaming,
            openai_api_key=os.getenv("OPENROUTER_API_KEY"),
            openai_api_base=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        )
    if provider == "openai":
        _require_any_env("openai", "OPENAI_API_KEY")
        return ChatOpenAI(model=MODEL_NAME, temperature=TEMPERATURE, streaming=streaming)
    if provider == "anthropic":
        _require_any_env("anthropic", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
        return ChatAnthropic(model=MODEL_NAME, temperature=TEMPERATURE, streaming=streaming)
    if provider == "google":
        _require_any_env("google", "GOOGLE_API_KEY")
        google_chat_model = _get_google_chat_model()
        return google_chat_model(model=MODEL_NAME, temperature=TEMPERATURE)

    raise ValueError(
        f"Unsupported LLM_PROVIDER={LLM_PROVIDER!r}. "
        f"Supported values are 'openrouter', 'openai', 'anthropic', and 'google'."
    )


def build_llm_with_tools() -> Any:
    """Create an LLM instance with tool bindings applied."""
    llm = build_llm()
    tools = get_tools()
    if tools:
        return llm.bind_tools(tools)
    return llm


def get_llm_with_tools() -> Any:
    """Return the shared LLM service, creating it on first use."""
    global _llm_with_tools
    if _llm_with_tools is None:
        _llm_with_tools = build_llm_with_tools()
    return _llm_with_tools


def set_llm_with_tools(llm: Any) -> Any:
    """Replace the shared LLM service explicitly."""
    global _llm_with_tools
    _llm_with_tools = llm
    return llm


def reset_llm_with_tools() -> None:
    """Drop the shared LLM service so it will be rebuilt on next use."""
    global _llm_with_tools
    _llm_with_tools = None
