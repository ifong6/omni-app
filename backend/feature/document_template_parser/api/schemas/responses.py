from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class JobInitResponse(BaseModel):
    """Response for POST /templates/convert/*"""
    job_id: str
    status: str = "pending"


class JobStatusResponse(BaseModel):
    """Response for GET /templates/jobs/{job_id}"""
    job_id: str
    status: str
    current_step: str = ""
    iteration: int = 0
    pixel_match_score: float = Field(default=0.0, alias="ssim_score")  # Backward compatibility
    pixel_diff_pct: float = 0.0
    error: Optional[str | Dict[str, Any]] = None  # Can be structured error dict
    layout_editor_ready: bool = False

    class Config:
        populate_by_name = True  # Allow both pixel_match_score and ssim_score


class PublishInfo(BaseModel):
    local_path: str
    published_to_onedrive: bool = False
    onedrive_item_id: Optional[str] = None
    onedrive_name: Optional[str] = None
    onedrive_url: Optional[str] = None
    folder_path: Optional[str] = None


class JobResultResponse(BaseModel):
    """Response for GET /templates/jobs/{job_id}/result"""
    job_id: str
    status: str
    jsx: Optional[str] = None
    pixel_match_score: float = Field(default=0.0, alias="ssim_score")  # Backward compatibility
    iterations: int = 0
    publish_info: Optional[PublishInfo] = None
    error: Optional[str | Dict[str, Any]] = None  # Can be structured error dict

    class Config:
        populate_by_name = True  # Allow both pixel_match_score and ssim_score
