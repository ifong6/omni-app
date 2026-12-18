from enum import Enum
from typing import Optional
from pydantic import BaseModel


class BaseRequest(BaseModel):
    session_id: str
    message: str
    # True when the message was sent by a button / chip (its text is not the user's own words),
    # so it must not change the reply language (util_services/language.py).
    from_button: bool = False


class UserRequest(BaseRequest):
    user_id: Optional[str] = None
    # Active page context from the frontend (e.g. {"active_quo_no": "...",
    # "active_job_no": "..."}) so the agent can act on the quotation/job the
    # user is viewing without them typing the identifier.
    context: Optional[dict] = None


class HumanFeedbackRequest(BaseRequest):
    pass


class FinanceDirectRequest(BaseRequest):
    intent: str
    # Same page context as UserRequest.context (the job / quotation the chips
    # refer to), so the message doesn't have to repeat the job number.
    context: Optional[dict] = None


class QuickActionItem(BaseModel):
    id: int
    label: str
    icon_key: str
    intent: Optional[str] = None
    placeholder: Optional[str] = None
    sort_order: int
    # Without an intent: `prompt` is sent as a chat message (defaults to the label);
    # `route` opens an app page instead of chatting (e.g. "/finance/reconcile/upload").
    prompt: Optional[str] = None
    route: Optional[str] = None


class QuickActionsResponse(BaseModel):
    actions: list[QuickActionItem]
