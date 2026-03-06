from typing import List
from pydantic import BaseModel, Field


class DocumentState(BaseModel):
    raw_pdf_path: str
    raw_markdown: str = ""        # Output from LlamaCloud
    doc_type: str = ""            # Classified type: "quotation", "invoice", etc.

    # Chunked Markdown (Input for LLMs)
    header_md: str = ""
    body_md: str = ""
    footer_md: str = ""

    # Generated HTML Templates (Output from LLMs)
    header_html: str = ""
    body_html: str = ""
    footer_html: str = ""

    # Final Outputs & Validation
    final_html: str = ""
    errors: List[str] = Field(default_factory=list)        # Track errors for the self-correction loop
    fix_attempts: int = 0
    max_fix_attempts: int = 3
