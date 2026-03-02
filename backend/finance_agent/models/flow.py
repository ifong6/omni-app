from typing import TypedDict, NotRequired
from typing_extensions import Required
from datetime import datetime
from uuid import UUID


class FlowRow(TypedDict, total=False):
    """
    Row shape returned from the database for flow table.

    Uses Required/NotRequired to specify which fields are guaranteed.
    """
    id: Required[str | UUID]  # Accept both str and UUID for flexibility
    session_id: Required[str | UUID]  # Accept both str and UUID for flexibility
    user_request_summary: Required[str]
    created_at: Required[datetime]  # Automatically set by database
    identified_agents: list[str]


class FlowCreate(TypedDict, total=False):
    """
    Payload for creating a new flow log entry.

    id and session_id are required for creation.
    Accepts both str and UUID - repository handles conversion.
    """
    id: Required[str | UUID]
    session_id: Required[str | UUID]
    user_request_summary: Required[str]
    identified_agents: list[str]


class FlowUpdate(TypedDict, total=False):
    """
    Payload for updating an existing flow log.

    All fields are optional - only provided fields will be updated.
    """
    user_request_summary: str | None
    identified_agents: str | None
