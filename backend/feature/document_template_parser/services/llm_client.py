"""LLM service client for the document-template-parser pipeline."""

import os
from langchain_openai import ChatOpenAI
from typing import Type, Optional, TypeVar
from pydantic import BaseModel
# from langchain_core.messages import SystemMessage, HumanMessage

T = TypeVar("T", bound=BaseModel)


def get_llm(model: str | None = None) -> ChatOpenAI:
    """Return a ChatOpenAI instance configured for OpenRouter."""
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is required")

    return ChatOpenAI(
        model=model or os.getenv("OPENAI_MODEL", "gpt-4o"),
        temperature=0,
        openai_api_key=api_key,
        openai_api_base=os.getenv(
            "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
        ),
    )


# def invoke_llm(system_prompt: str, user_content: str, model: str | None = None) -> str:
#     """
#     Send a system + user message to the LLM and return the text response.
#     """
#     llm = get_llm(model)
#     messages = [
#         SystemMessage(content=system_prompt),
#         HumanMessage(content=user_content),
#     ]
#     response = llm.invoke(messages)
#     return response.content

def invoke_llm(prompt: str, response_model: Type[T], llm_model: Optional[str] = None) -> T:
    llm = get_llm(llm_model)
    structured_llm = llm.with_structured_output(response_model)
    return structured_llm.invoke(prompt)
