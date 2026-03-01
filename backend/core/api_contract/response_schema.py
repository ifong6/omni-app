from typing import Any, Optional, Literal
from pydantic import BaseModel, Field


class ResponseFlag(BaseModel):
    routed_agents: list[str] = Field(default_factory=list)
    no_subagent_needed: bool = True


class AgentOrchestratorResponse(BaseModel):
    status: Literal["success", "interrupt", "error"]
    messages: str
    flag: ResponseFlag
    session_id: Optional[str] = None
    result: Optional[Any] = None
