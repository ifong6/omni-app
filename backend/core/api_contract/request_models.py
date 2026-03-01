from enum import Enum
from typing import Optional
from pydantic import BaseModel


class BaseRequest(BaseModel):
    session_id: str
    message: str


class UserRequest(BaseRequest):
    pass


class HumanFeedbackRequest(BaseRequest):
    pass
