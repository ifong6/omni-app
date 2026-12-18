"""What a user's reply to a question Omni asked means — read by the LLM, not by pattern matching."""

import logging
from typing import Literal

from pydantic import BaseModel, Field

from util_services.llm_wrapper import invoke_llm
from util_services.prompt_registry import get_prompt

logger = logging.getLogger(__name__)


class ReplyKind(BaseModel):
    kind: Literal["accept", "decline", "cancel", "answer", "new_request"] = Field(
        description="accept = yes; decline = no to this question; cancel = stop the whole task; "
                    "answer = gives what was asked; new_request = asks something else.")


def read_reply(question: str, reply: str) -> str:
    """accept / decline / cancel / answer / new_request. On an LLM failure: answer (the flow carries on as before)."""
    try:
        return invoke_llm(get_prompt("core.reply_to_question", question=question, reply=reply), ReplyKind).kind
    except Exception:
        logger.warning("[reply_reader] failed", exc_info=True)
        return "answer"
