from typing import Optional
from pydantic import BaseModel, Field


class ConvertReferenceRequest(BaseModel):
    """Request body for POST /templates/convert/reference"""
    source_type: str = Field(
        description="Input type: 'onedrive' | 'url' | 'path'",
        examples=["onedrive"],
    )
    source_ref: str = Field(
        description="OneDrive item ID, download URL, or local file path",
        examples=["01ABCDEF123456"],
    )
    access_token: Optional[str] = Field(
        None,
        description="OAuth access token (required for OneDrive)",
    )
    publish_to_onedrive: bool = Field(
        default=False,
        description="Upload the result template back to OneDrive",
    )
    onedrive_folder: str = Field(
        default="/templates",
        description="OneDrive folder path for publishing",
    )
    template_filename: Optional[str] = Field(
        None,
        description="Custom filename for the published template (e.g. 'quotation.jsx')",
    )
