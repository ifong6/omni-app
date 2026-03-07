"""
Claude client is handled via the shared invoke_llm wrapper.

Usage in graph nodes:
    from backend.util_services.llm_wrapper import invoke_llm
    response = invoke_llm(prompt, ClaudeMergeOutput, llm_model=settings.CLAUDE_MODEL)

This file is kept for potential future use (e.g., streaming responses,
multi-turn conversations, or direct Anthropic API calls).
"""

# Re-export settings for convenience if needed
from ...config.settings import settings

CLAUDE_MODEL = settings.CLAUDE_MODEL
