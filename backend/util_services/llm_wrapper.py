import os
import re
import json
import asyncio
import random
from typing import Any, List, Optional, TypeVar, Type, Union, cast
from pydantic import BaseModel
from langchain_openai import ChatOpenAI
from langchain_core.exceptions import LangChainException, OutputParserException
from langchain_core.runnables import RunnableLambda
from dotenv import load_dotenv
from util_services import timing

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


def workflow_model() -> Optional[str]:
    """Model for the chat/agent workflow (core/ orchestrator + finance_agent).

    Set WORKFLOW_LLM_MODEL to scope a model to the workflow only; other
    features keep their own models / the OPENAI_MODEL default. Returns None
    when unset, which falls back to get_llm's default.
    """
    load_dotenv()
    return os.getenv("WORKFLOW_LLM_MODEL") or None


def get_llm(llm_model: Optional[str] = None) -> ChatOpenAI:
    load_dotenv()
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is required")

    return ChatOpenAI(
        model=llm_model or os.getenv("OPENAI_MODEL", "openai/gpt-4o"),
        temperature=0,
        api_key=api_key,
        base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        timeout=60,         # 60s HTTP request timeout (prevents hour-long hangs on 502)
        max_retries=0,      # Disable SDK internal retries; invoke_llm_async handles retries
        callbacks=[timing.CALLBACK],   # per-request timing (debug.timing)
    )


# Structured output normally forces a tool call (tool_choice = the schema). Some models refuse any forced
# tool_choice (Claude Sonnet 5.5: 'type "tool" and "any" are not supported'); for those the tool is offered
# with tool_choice "auto" and the prompt asks for it. Learned per model on the first refusal.
_AUTO_TOOL_MODELS: set = set()


def _refuses_forced_tool(error: Exception) -> bool:
    text = str(error)
    return "tool_choice" in text and "not supported" in text


def _tool_or_json(schema: Type[T]):
    """Parse the first tool call; if the model answered in text instead, the JSON object in it."""
    def parse(message: Any) -> T:
        calls = getattr(message, "tool_calls", None) or []
        if calls:
            return schema(**calls[0]["args"])
        content = message.content
        text = content if isinstance(content, str) else "".join(
            p.get("text", "") for p in content if isinstance(p, dict))
        decoder = json.JSONDecoder()
        for start in [m.start() for m in re.finditer(r"\{", text or "")]:   # first object that fits the schema
            try:
                obj, _ = decoder.raw_decode(text, start)
                if isinstance(obj, dict) and set(obj) & set(schema.model_fields):   # not a nested piece
                    return schema.model_validate(obj)
            except Exception:
                continue
        raise OutputParserException("the model answered without calling the tool")   # retried by the loop
    return RunnableLambda(parse)


def _structured(llm: ChatOpenAI, response_model: Type[T]):
    if llm.model_name in _AUTO_TOOL_MODELS:
        return llm.bind_tools([response_model], tool_choice="auto") | _tool_or_json(response_model)
    return llm.with_structured_output(response_model)


def _for_auto_tool(prompt: Union[str, List[Any]], response_model: Type[T]) -> Union[str, List[Any]]:
    if isinstance(prompt, str):
        return prompt + f"\n\nReply only by calling the {response_model.__name__} tool."
    return prompt


async def invoke_llm_async(
    prompt: Union[str, List[Any]],   # text, or LangChain messages (e.g. text + image)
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
    structured_llm = _structured(llm, response_model)

    last_error = None
    attempt = 0
    while attempt < max_retries:
        auto_tool = llm.model_name in _AUTO_TOOL_MODELS
        try:
            result = await asyncio.wait_for(
                asyncio.to_thread(structured_llm.invoke,
                                  _for_auto_tool(prompt, response_model) if auto_tool else prompt),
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
            if not auto_tool and _refuses_forced_tool(e):
                _AUTO_TOOL_MODELS.add(llm.model_name)      # switch this model to tool_choice "auto"; not a retry
                structured_llm = _structured(llm, response_model)
                print(f"  [LLM] {llm.model_name} refuses a forced tool call — using tool_choice auto")
                continue
            if not _is_retryable_error(e):
                raise  # Fail fast on auth, validation errors
            if attempt < max_retries - 1:
                print(f"  [LLM RETRY] Attempt {attempt + 1}/{max_retries} failed: {str(e)[:100]}")
                await _async_exponential_backoff(attempt)
        attempt += 1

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
            # Keep the request's timing scope in the worker thread.
            future = pool.submit(timing.carry(_run_in_new_loop))
            try:
                return future.result(timeout=total_timeout)
            except concurrent.futures.TimeoutError:
                future.cancel()
                raise TimeoutError(
                    f"LLM call timed out after {total_timeout}s (all retries exhausted)"
                )
    else:
        return asyncio.run(invoke_llm_async(prompt, response_model, llm_model))
