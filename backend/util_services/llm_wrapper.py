import os
from typing import Optional, TypeVar, Type, cast
from pydantic import BaseModel
from pydantic.v1 import SecretStr
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv

T = TypeVar("T", bound=BaseModel)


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
    )


def invoke_llm(prompt: str, response_model: Type[T], llm_model: Optional[str] = None) -> T:
    llm = get_llm(llm_model)
    structured_llm = llm.with_structured_output(response_model)
    return cast(T, structured_llm.invoke(prompt))
