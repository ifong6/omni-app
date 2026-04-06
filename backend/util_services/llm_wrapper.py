import os
import asyncio
import random
from typing import Optional, TypeVar, Type, cast
from pydantic import BaseModel
from pydantic.v1 import SecretStr
from langchain_openai import ChatOpenAI
from langchain_core.exceptions import LangChainException
from dotenv import load_dotenv

T = TypeVar("T", bound=BaseModel)

# Retry configuration
MAX_RETRIES = 3
BASE_DELAY_SECONDS = 1.0
MAX_DELAY_SECONDS = 10.0
LLM_CALL_TIMEOUT_SECONDS = 60  # Per-call timeout (seconds)


class LLMRetryException(Exception):
    """Raised when LLM invocation fails after all retry attempts."""

    def __init__(self, message: str, attempt_count: int, last_error: Exception):
        self.attempt_count = attempt_count
        self.last_error = last_error
        super().__init__(message)


def _is_retryable_error(error: Exception) -> bool:
    """Check exception type/message for transient errors."""
    error_str = str(error).lower()
    # Rate limits
    if any(x in error_str for x in ["rate limit", "429", "quota", "too many requests"]):
        return True
    # Network/server errors
    if any(x in error_str for x in ["timeout", "503", "502", "500", "overloaded"]):
        return True
    return isinstance(error, LangChainException)


async def _async_exponential_backoff(attempt: int, base_delay: float = BASE_DELAY_SECONDS):
    """Exponential backoff with 0-10% jitter."""
    delay = min(base_delay * (2 ** attempt), MAX_DELAY_SECONDS)
    jitter = random.uniform(0, delay * 0.1)
    await asyncio.sleep(delay + jitter)


def get_llm(llm_model: Optional[str] = None) -> ChatOpenAI:
    load_dotenv()
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is required")

    return ChatOpenAI(
        model=llm_model or os.getenv("OPENAI_MODEL", "openai/gpt-4o"),
        temperature=0,
        api_key=SecretStr(api_key),
        base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        timeout=60,         # 60s HTTP request timeout (prevents hour-long hangs on 502)
        max_retries=0,      # Disable SDK internal retries; invoke_llm_async handles retries
    )


async def invoke_llm_async(
    prompt: str,
    response_model: Type[T],
    llm_model: Optional[str] = None,
    max_retries: int = MAX_RETRIES,
    timeout: float = LLM_CALL_TIMEOUT_SECONDS,
) -> T:
    """
    Invoke LLM with retry logic, exponential backoff, and per-call timeout.

    Args:
        prompt: The prompt to send to the LLM
        response_model: Pydantic model for structured output
        llm_model: Optional model override
        max_retries: Maximum number of retry attempts
        timeout: Per-call timeout in seconds (default: 60s)

    Returns:
        Structured response of type T

    Raises:
        LLMRetryException: When all retries are exhausted
        Exception: For non-retryable errors (auth, validation)
    """
    llm = get_llm(llm_model)
    structured_llm = llm.with_structured_output(response_model)

    last_error = None
    for attempt in range(max_retries):
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(structured_llm.invoke, prompt),
                timeout=timeout,
            )
            return cast(T, result)
        except asyncio.TimeoutError:
            last_error = TimeoutError(
                f"LLM call timed out after {timeout}s (attempt {attempt + 1}/{max_retries})"
            )
            print(f"  [LLM TIMEOUT] Attempt {attempt + 1}/{max_retries}: timed out after {timeout}s")
            if attempt < max_retries - 1:
                await _async_exponential_backoff(attempt)
        except Exception as e:
            last_error = e
            if not _is_retryable_error(e):
                raise  # Fail fast on auth, validation errors
            if attempt < max_retries - 1:
                print(f"  [LLM RETRY] Attempt {attempt + 1}/{max_retries} failed: {str(e)[:100]}")
                await _async_exponential_backoff(attempt)

    raise LLMRetryException(
        f"LLM invocation failed after {max_retries} attempts",
        attempt_count=max_retries,
        last_error=last_error
    )


def invoke_llm(prompt: str, response_model: Type[T], llm_model: Optional[str] = None) -> T:
    """
    Synchronous wrapper for invoke_llm_async.

    Automatically detects if called from within a running event loop
    (e.g. inside an async pipeline) and avoids nested asyncio.run().
    Total timeout: per-call timeout × max retries + backoff headroom.
    """
    # Overall timeout: enough for all retries + backoff
    total_timeout = LLM_CALL_TIMEOUT_SECONDS * MAX_RETRIES + MAX_DELAY_SECONDS * MAX_RETRIES

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        # Already inside an async context — run in a separate thread
        import concurrent.futures

        def _run_in_new_loop():
            return asyncio.run(invoke_llm_async(prompt, response_model, llm_model))

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_run_in_new_loop)
            try:
                return future.result(timeout=total_timeout)
            except concurrent.futures.TimeoutError:
                future.cancel()
                raise TimeoutError(
                    f"LLM call timed out after {total_timeout}s (all retries exhausted)"
                )
    else:
        return asyncio.run(invoke_llm_async(prompt, response_model, llm_model))
