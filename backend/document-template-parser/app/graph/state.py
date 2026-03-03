from typing import TypedDict, List


class DocumentState(TypedDict):
    raw_pdf_path: str
    raw_markdown: str        # Output from LlamaCloud
    doc_type: str            # Classified type: "quotation", "invoice", etc.

    # Chunked Markdown (Input for LLMs)
    header_md: str
    body_md: str
    footer_md: str

    # Generated HTML Templates (Output from LLMs)
    header_html: str
    body_html: str
    footer_html: str

    # Final Outputs & Validation
    final_html: str
    errors: List[str]        # Track errors for the self-correction loop
