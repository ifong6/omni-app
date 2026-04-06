from enum import Enum
from typing import Optional
from pydantic import BaseModel


class BaseRequest(BaseModel):
    session_id: str
    message: str


class UserRequest(BaseRequest):
    user_id: Optional[str] = None


class HumanFeedbackRequest(BaseRequest):
    pass


class FinanceDirectRequest(BaseRequest):
    intent: str


class QuickActionItem(BaseModel):
    id: int
    label: str
    icon_key: str
    intent: Optional[str] = None
    placeholder: Optional[str] = None
    sort_order: int


class QuickActionsResponse(BaseModel):
    actions: list[QuickActionItem]
