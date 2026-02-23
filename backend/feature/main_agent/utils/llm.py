import os
from typing import TypeVar, Type
from pydantic import BaseModel
from langchain_openai import ChatOpenAI

T = TypeVar("T", bound=BaseModel)


def invoke_openai_llm(prompt: str, response_model: Type[T]) -> T:
    llm = ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o"),
        temperature=0,
    )
    structured_llm = llm.with_structured_output(response_model)
    return structured_llm.invoke(prompt)
