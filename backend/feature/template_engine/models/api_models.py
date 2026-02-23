from pydantic import BaseModel
from typing import List, Optional
from shared.constants import DEFAULT_DOC_TYPE


class TemplateField(BaseModel):
    key: str
    label: str
    field_type: str
    order_index: int
    section: Optional[str] = None
    metadata: Optional[dict] = {}


class Template(BaseModel):
    id: str
    user_id: str
    name: str
    doc_type: str
    layout_html: str
    fields: List[TemplateField]
    created_at: str
    updated_at: str


class ExtractCreateRequest(BaseModel):
    pdf_path: str
    user_id: str
    doc_type: str = DEFAULT_DOC_TYPE
    template_name: Optional[str] = None


class AutofillRequest(BaseModel):
    pdf_path: str
    template_id: str
    user_id: str
