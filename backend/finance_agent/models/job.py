from typing import Optional

from pydantic import BaseModel


class CreateJobResponse(BaseModel):
    """Structured response from create_job_tool."""
    status_code: int
    success: bool
    message: str
    job_no: Optional[str] = None
    title: Optional[str] = None
    validated: bool


class UpdateJobResponse(BaseModel):
    """Structured response from update_job_tool."""
    status_code: int
    success: bool
    message: str
    job_no: Optional[str] = None
    title: Optional[str] = None
    validated: bool


class QueryJobsResponse(BaseModel):
    """Structured response from job query tools."""
    status_code: int
    success: bool
    message: str
    jobs: list
    count: int
