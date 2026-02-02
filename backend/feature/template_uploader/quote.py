"""
Multilingual Quotation Extractor
Supports both Chinese (繁體中文/简体中文) and English documents.
Extracts structured quotation data from PDF files.
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from llama_cloud_services import LlamaExtract
from llama_cloud import ExtractConfig, ExtractMode

from pydantic import BaseModel, Field
from enum import Enum

##################################

from typing import Optional, List

# Gemini-based HTML generation (faithful reproduction)
try:
    from feature.template_uploader.services.core.gemini_generator import generate_html_from_pdf
    GEMINI_HTML_AVAILABLE = True
except ImportError:
    GEMINI_HTML_AVAILABLE = False

# PDF to HTML conversion (legacy fallback)
try:
    import fitz  # PyMuPDF
    PDF_TO_HTML_AVAILABLE = True
except ImportError:
    PDF_TO_HTML_AVAILABLE = False

# HTML sanitization
try:
    from .html_sanitizer import sanitize_html
    HTML_SANITIZATION_AVAILABLE = True
except ImportError:
    HTML_SANITIZATION_AVAILABLE = False
    print("Warning: HTML sanitization not available. Install 'bleach' package.")


# --- API key handling ---
# Load .env and .env.local if present; require LLAMA_CLOUD_API_KEY to be set.
#
# We support both:
# - Environment files in the backend folder (next to this file)
# - Environment files in the project root (the parent of the backend folder)
# so that you can run the app from either the backend directory or the repo root.
base_dir = Path(__file__).resolve().parent
project_root = base_dir.parent

# 1) Load env from project root (preferred location)
load_dotenv(dotenv_path=project_root / ".env", override=False)
load_dotenv(dotenv_path=project_root / ".env.local", override=True)

# 2) Then load env from backend folder as a fallback / override
load_dotenv(dotenv_path=base_dir / ".env", override=False)
load_dotenv(dotenv_path=base_dir / ".env.local", override=True)
if "LLAMA_CLOUD_API_KEY" not in os.environ:
    raise RuntimeError(
        "LLAMA_CLOUD_API_KEY is not set. Add it to .env.local or .env in the project folder."
    )

# Optionally, provide your project id, if not, it will use the 'Default' project
llama_extract = LlamaExtract()

# Quotation schema - optimized for both Chinese and English documents
# All string fields support Unicode characters (Chinese, English, etc.)
class QuotationLineItem(BaseModel):
    line_no: int = Field(description="Line number of the item (行號)")
    description: str = Field(description="Item description in English or Chinese (項目描述)")
    quantity: float = Field(description="Quantity (數量)")
    unit: str = Field(description="Unit of measure in English or Chinese (單位), e.g., Lot, 項, 套")
    unit_price_mop: float = Field(description="Unit price in MOP (單價)")
    subtotal_mop: float = Field(description="Line subtotal in MOP (小計)")

class Quotation(BaseModel):
    company_name: str = Field(description="Issuing company name in English or Chinese (公司名稱), e.g., CHUNPAK ENGINEERING CONSULTANCY, LTD. or 長聯建築工程有限公司")
    client_name: str = Field(description="Client name on the quotation in English or Chinese (客戶名稱)")
    quotation_number: str = Field(description="Quotation number (報價單號碼), may include version suffix like V1")
    quotation_date: str = Field(description="Quotation date (報價日期) in any format")
    address: Optional[str] = Field(default=None, description="Client address in English or Chinese (地址), if present")
    project_name: Optional[str] = Field(default=None, description="Project name/title in English or Chinese (項目名稱)")
    currency: str = Field(default="MOP", description="Currency used (貨幣), typically MOP")
    line_items: List[QuotationLineItem] = Field(description="List of line items in the quotation (項目清單)")
    subtotal_mop: float = Field(description="Subtotal amount in MOP before discounts (小計)")
    project_discount_mop: Optional[float] = Field(default=None, description="Project discount amount in MOP (項目折扣), negative number if shown in red or parentheses")
    total_mop: float = Field(description="Total amount in MOP after discounts (總計)")


# System prompt to optimize for multilingual extraction (Chinese and English)
multilingual_prompt = """Extract quotation information from documents that may be in English, Chinese (繁體中文/简体中文), or mixed languages. 
Preserve original text exactly as written - do not translate company names, addresses, or descriptions.
For dates, extract in the format shown in the document.
For monetary values, extract numeric values only (remove currency symbols like $ or MOP when storing)."""

config = ExtractConfig(
    use_reasoning=True,
    cite_sources=True,
    extraction_mode=ExtractMode.MULTIMODAL,
    invalidate_cache=True,  # Set to True to force fresh extraction (no caching)
    system_prompt=multilingual_prompt,  # Instruct model to handle both Chinese and English
)

# Display model configuration
print("=" * 60)
print("LLM Model Configuration:")
print(f"  Extraction Mode: {config.extraction_mode}")
if hasattr(config, 'parse_model') and config.parse_model:
    print(f"  Parse Model: {config.parse_model}")
else:
    # Default for MULTIMODAL mode is gemini-2.0-flash
    print(f"  Parse Model: gemini-2.0-flash (default for MULTIMODAL mode)")
if hasattr(config, 'extract_model') and config.extract_model:
    print(f"  Extract Model: {config.extract_model}")
print("=" * 60)
print()

# Creating Agent upon first time
# agent = llama_extract.create_agent(
#    name="filing-parser-2", data_schema=Quotation, config=config
#)

##################################

def extract_quotation(pdf_path: str | Path) -> dict:
    """
    Extract quotation data from a PDF file.
    
    Args:
        pdf_path: Path to the PDF file (string or Path object)
    
    Returns:
        Dictionary containing the extracted quotation data and HTML output
        Format: {
            'data': {...extracted quotation data...},
            'html': '...HTML content from PDF...' (if available)
        }
    """
    pdf_path = Path(pdf_path)
    
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found at {pdf_path}. Please check the filename.")

    filing_info = llama_extract.extract(
        files=[str(pdf_path)],
        data_schema=Quotation,
        config=config,
    )

    # Convert Pydantic model to dict for JSON serialization
    # Handle both Pydantic model instances and dictionaries
    data = filing_info.data
    if hasattr(data, 'model_dump'):
        extracted_data = data.model_dump()
    elif isinstance(data, dict):
        extracted_data = data
    else:
        # Fallback: try to convert to dict
        extracted_data = dict(data) if hasattr(data, '__dict__') else data
    
    # Try to get HTML output from the filing_info first
    html_content = None
    if hasattr(filing_info, 'html') and filing_info.html:
        html_content = filing_info.html
    elif hasattr(filing_info, 'markdown') and filing_info.markdown:
        # If only markdown is available, we can convert it or use it as-is
        html_content = filing_info.markdown
    elif hasattr(filing_info, 'pages') and filing_info.pages:
        # Some versions might have pages with HTML
        html_parts = []
        for page in filing_info.pages:
            if hasattr(page, 'html') and page.html:
                html_parts.append(page.html)
        if html_parts:
            html_content = '\n'.join(html_parts)
    
    # If HTML not available from LlamaCloud, generate faithful HTML via Gemini
    if not html_content and GEMINI_HTML_AVAILABLE:
        try:
            html_content = generate_html_from_pdf(pdf_path)
        except Exception as e:
            print(f"Warning: Gemini HTML generation failed: {e}")

    # Last resort fallback: PyMuPDF basic conversion
    if not html_content and PDF_TO_HTML_AVAILABLE:
        try:
            html_content = _convert_pdf_to_html(pdf_path)
        except Exception as e:
            print(f"Warning: Could not convert PDF to HTML: {e}")
    
    # Sanitize HTML content before returning
    if html_content and HTML_SANITIZATION_AVAILABLE:
        try:
            html_content = sanitize_html(html_content)
        except Exception as e:
            print(f"Warning: HTML sanitization failed: {e}")
            # If sanitization fails, set to None for safety
            html_content = None

    # Return both extracted data and HTML
    result = {
        'data': extracted_data
    }
    
    if html_content:
        result['html'] = html_content
    
    return result


def _convert_pdf_to_html(pdf_path: Path) -> str:
    """
    Convert PDF file to HTML format using PyMuPDF.
    
    Args:
        pdf_path: Path to the PDF file
    
    Returns:
        HTML string representation of the PDF content
    """
    if not PDF_TO_HTML_AVAILABLE:
        return None
    
    doc = fitz.open(str(pdf_path))
    html_parts = []
    
    # Create HTML structure
    html_parts.append('<!DOCTYPE html>')
    html_parts.append('<html>')
    html_parts.append('<head>')
    html_parts.append('<meta charset="UTF-8">')
    html_parts.append('<meta name="viewport" content="width=device-width, initial-scale=1.0">')
    html_parts.append('<title>PDF Document</title>')
    html_parts.append('<style>')
    html_parts.append('body { font-family: Arial, sans-serif; margin: 20px; line-height: 1.6; }')
    html_parts.append('.page { margin-bottom: 30px; page-break-after: always; }')
    html_parts.append('.page-content { border: 1px solid #ddd; padding: 20px; background: white; }')
    html_parts.append('</style>')
    html_parts.append('</head>')
    html_parts.append('<body>')
    
    # Convert each page
    for page_num in range(len(doc)):
        page = doc[page_num]
        
        # Get text content
        text = page.get_text("html")
        
        html_parts.append(f'<div class="page">')
        html_parts.append(f'<div class="page-content">')
        html_parts.append(f'<h2>Page {page_num + 1}</h2>')
        
        # If get_text("html") returns HTML, use it directly
        # Otherwise, wrap the text in paragraphs
        if text.strip().startswith('<'):
            html_parts.append(text)
        else:
            # Format plain text as HTML
            lines = text.split('\n')
            for line in lines:
                if line.strip():
                    html_parts.append(f'<p>{line.strip()}</p>')
        
        html_parts.append('</div>')
        html_parts.append('</div>')
    
    html_parts.append('</body>')
    html_parts.append('</html>')
    
    doc.close()
    
    return '\n'.join(html_parts)


# Main execution (for direct script execution)
if __name__ == "__main__":
    # PDF file selection - supports both English and Chinese filenames
    # Change this to extract from a different PDF file
    pdf_path = base_dir.parent / "public" / "浚珀-Q-JCP- 25-43-1 長聯建築工程有限公司-A3連接橋D匝道箱樑木模板支撐架計算.pdf"
    # Alternative PDFs you can use:
    # pdf_path = base_dir.parent / "public" / "Q-JCP-25-43-1.pdf"
    # pdf_path = base_dir.parent / "public" / "浚珀-INV-JCP- 25-43-1 長聯建築工程有限公司-A3連接橋D匝道箱樑木模板支撐架計算.pdf"

    result = extract_quotation(pdf_path)
    
    # Display extraction results
    print("\n" + "=" * 60)
    print("Extraction Results:")
    print("=" * 60)
    print(result)

# Display metadata including model info if available
# print("\n" + "=" * 60)
# print("Extraction Metadata:")
# print("=" * 60)
# meta = filing_info.extraction_metadata

# Check if model information is in metadata
# if "extraction_runs" in meta and len(meta["extraction_runs"]) > 0:
#     extraction_run = meta["extraction_runs"][0]
#     if "model" in extraction_run:
#         print(f"Model used: {extraction_run['model']}")
#     if "parse_model" in extraction_run:
#         print(f"Parse model used: {extraction_run['parse_model']}")
#     if "extract_model" in extraction_run:
#         print(f"Extract model used: {extraction_run['extract_model']}")

# Print full metadata for debugging (commented out by default)
# import json
# print("\nFull metadata:")
# print(json.dumps(meta, indent=2, default=str))
