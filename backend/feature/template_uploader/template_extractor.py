"""
Template Extractor
Extracts template structure (headers/fields) from PDFs without storing actual values.
Used to build reusable form templates.
"""
import os
import asyncio
from pathlib import Path
from typing import List, Dict, Optional
from pydantic import BaseModel, Field

from dotenv import load_dotenv
from llama_cloud_services import LlamaExtract
from llama_cloud import ExtractConfig, ExtractMode

# Try to import nest_asyncio for handling event loop issues in Flask
try:
    import nest_asyncio
    nest_asyncio.apply()
    NEST_ASYNCIO_AVAILABLE = True
except ImportError:
    NEST_ASYNCIO_AVAILABLE = False

# Load environment
base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=False)
load_dotenv(dotenv_path=base_dir / ".env.local", override=True)

if "LLAMA_CLOUD_API_KEY" not in os.environ:
    raise RuntimeError(
        "LLAMA_CLOUD_API_KEY is not set. Add it to .env.local or .env in the project folder."
    )

llama_extract = LlamaExtract()

# Template Field Schema - defines structure only (no values)
class TemplateField(BaseModel):
    """A single field in a template - structure only, no values"""
    key: str = Field(description="Canonical internal key (e.g., 'customer_name', 'total_amount')")
    label: str = Field(description="UI-facing label (e.g., 'Customer Name', 'Total Amount')")
    source_header: Optional[str] = Field(default=None, description="Original PDF header text (e.g., 'Bill To', 'Total')")
    field_type: str = Field(description="Field type: text, number, date, currency, textarea, select")
    required: bool = Field(default=False, description="Whether this field is required")
    section: Optional[str] = Field(default=None, description="Section/group name (e.g., 'Header', 'Customer', 'Totals')")
    order_index: int = Field(default=0, description="Display order (lower numbers first)")

class TemplateStructure(BaseModel):
    """Template structure extracted from PDF - headers/fields only, no values"""
    doc_type: str = Field(description="Document type: quotation, invoice, receipt, contract, purchase-order")
    fields: List[TemplateField] = Field(description="List of fields/headers found in the document")
    layout_html: Optional[str] = Field(default=None, description="HTML layout/structure of the document")
    metadata: Dict = Field(default_factory=dict, description="Additional metadata (page count, dimensions, etc.)")

# System prompt for template extraction (structure only, no values)
template_extraction_prompt = """Extract ONLY the structure and headers from this document. 
Do NOT extract actual values or data.
Identify:
- Field names/headers (e.g., "Customer Name", "Date", "Total")
- Field types (text, number, date, currency, etc.)
- Field groupings/sections (Header, Customer Info, Line Items, Totals, etc.)
- Field order/position
- Whether fields are required

Return the structure as a list of fields with their properties, but NO actual values."""

template_config = ExtractConfig(
    use_reasoning=True,
    cite_sources=True,
    extraction_mode=ExtractMode.MULTIMODAL,
    invalidate_cache=True,
    system_prompt=template_extraction_prompt,
)

def extract_template_structure(pdf_path: str | Path, doc_type: str = "quotation") -> Dict:
    """
    Extract template structure (headers/fields) from a PDF file.
    This extracts ONLY the structure, not actual values.
    
    Args:
        pdf_path: Path to the PDF file
        doc_type: Document type (quotation, invoice, receipt, contract, purchase-order)
    
    Returns:
        Dictionary containing template structure:
        {
            'doc_type': 'quotation',
            'fields': [
                {
                    'key': 'customer_name',
                    'label': 'Customer Name',
                    'source_header': 'Bill To',
                    'field_type': 'text',
                    'required': True,
                    'section': 'Customer',
                    'order_index': 1
                },
                ...
            ],
            'layout_html': '...HTML structure...',
            'metadata': {...}
        }
    """
    pdf_path = Path(pdf_path)
    
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found at {pdf_path}")
    
    # Extract template structure using LlamaCloud
    # Handle potential event loop issues in Flask's synchronous context
    try:
        filing_info = llama_extract.extract(
            files=[str(pdf_path)],
            data_schema=TemplateStructure,
            config=template_config,
        )
    except RuntimeError as e:
        if "Event loop is closed" in str(e) or "no running event loop" in str(e).lower():
            # If event loop issues occur, try to handle them
            if not NEST_ASYNCIO_AVAILABLE:
                # If nest_asyncio is not available, provide helpful error message
                raise RuntimeError(
                    "Event loop error occurred. Install 'nest_asyncio' package to fix this: "
                    "pip install nest_asyncio"
                ) from e
            # nest_asyncio should already be applied at module level
            # Retry the extraction
            filing_info = llama_extract.extract(
                files=[str(pdf_path)],
                data_schema=TemplateStructure,
                config=template_config,
            )
        else:
            raise
    
    # Convert to dict
    data = filing_info.data
    if hasattr(data, 'model_dump'):
        template_data = data.model_dump()
    elif isinstance(data, dict):
        template_data = data
    else:
        template_data = dict(data) if hasattr(data, '__dict__') else data
    
    # Get HTML layout if available
    html_content = None
    if hasattr(filing_info, 'html') and filing_info.html:
        html_content = filing_info.html
    elif hasattr(filing_info, 'markdown') and filing_info.markdown:
        html_content = filing_info.markdown
    
    # Convert PDF to HTML if needed (for layout)
    if not html_content:
        try:
            import fitz
            doc = fitz.open(str(pdf_path))
            html_parts = []
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text("html")
                if text.strip().startswith('<'):
                    html_parts.append(text)
            doc.close()
            if html_parts:
                html_content = '\n'.join(html_parts)
        except ImportError:
            pass  # PyMuPDF not available
        except Exception as e:
            print(f"Warning: Could not extract HTML layout: {e}")
    
    # Get the extracted fields
    fields = template_data.get('fields', [])
    
    # Generate a clean HTML form skeleton from the fields (NOT from PDF content)
    # This creates an empty form structure that can be filled with data later
    html_skeleton = generate_html_skeleton(
        fields=fields,
        doc_type=doc_type,
        template_name=""  # Will be set when saved to database
    )
    
    # Build result
    result = {
        'doc_type': doc_type,
        'fields': fields,
        'layout_html': html_skeleton,  # Use generated skeleton instead of raw PDF HTML
        'metadata': {
            'page_count': None,  # Will be set if available
            'extracted_at': None  # Will be set by caller
        }
    }
    
    return result


def generate_html_skeleton(fields: List[Dict], doc_type: str = "quotation", template_name: str = "") -> str:
    """
    Generate a clean HTML form skeleton from template fields.
    Returns HTML with empty input fields organized by section.
    
    Args:
        fields: List of field dictionaries with keys like 'key', 'label', 'field_type', 'section'
        doc_type: Document type (quotation, invoice, receipt, etc.)
        template_name: Optional template name for display
    
    Returns:
        HTML string with empty form fields ready for autofill
    """
    # Group fields by section
    sections = {}
    for field in fields:
        section = field.get('section', 'Other')
        if section not in sections:
            sections[section] = []
        sections[section].append(field)
    
    # Sort fields within each section by order_index
    for section in sections:
        sections[section].sort(key=lambda f: f.get('order_index', 0))
    
    # Define section order for common document types
    section_order = [
        'Header', 'Company Info', 'Customer Info', 'Customer', 
        'Project Info', 'Quotation Details', 'Line Items', 
        'Totals', 'Remarks', 'Signatures', 'Issuer', 'Footer', 'Other'
    ]
    
    # Sort sections by predefined order
    sorted_sections = []
    for sec_name in section_order:
        if sec_name in sections:
            sorted_sections.append((sec_name, sections[sec_name]))
    # Add any remaining sections not in the predefined order
    for sec_name in sections:
        if sec_name not in section_order:
            sorted_sections.append((sec_name, sections[sec_name]))
    
    # Generate document type title
    doc_type_titles = {
        'quotation': 'Quotation',
        'invoice': 'Invoice',
        'receipt': 'Receipt',
        'purchase-order': 'Purchase Order',
        'contract': 'Contract'
    }
    doc_title = doc_type_titles.get(doc_type, doc_type.title())
    
    # Build HTML
    html_parts = []
    
    # HTML structure with embedded styles
    html_parts.append('''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>
        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            line-height: 1.6;
            color: #1a1a1a;
            background: #fff;
            padding: 40px;
            max-width: 900px;
            margin: 0 auto;
        }}
        .document-form {{
            background: #fff;
            border: 1px solid #e5e5e5;
            border-radius: 8px;
            overflow: hidden;
        }}
        .form-header {{
            background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%);
            color: white;
            padding: 30px 40px;
            text-align: center;
        }}
        .form-header h1 {{
            font-size: 28px;
            font-weight: 600;
            margin-bottom: 8px;
        }}
        .form-header .template-name {{
            font-size: 14px;
            opacity: 0.9;
        }}
        .form-section {{
            padding: 24px 40px;
            border-bottom: 1px solid #e5e5e5;
        }}
        .form-section:last-child {{
            border-bottom: none;
        }}
        .form-section h2 {{
            font-size: 16px;
            font-weight: 600;
            color: #4f46e5;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #e5e5e5;
        }}
        .fields-grid {{
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 20px;
        }}
        .fields-grid.single-column {{
            grid-template-columns: 1fr;
        }}
        .form-field {{
            display: flex;
            flex-direction: column;
        }}
        .form-field.full-width {{
            grid-column: span 2;
        }}
        .form-field label {{
            font-size: 12px;
            font-weight: 600;
            color: #666;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 6px;
        }}
        .form-field label .required {{
            color: #ef4444;
            margin-left: 2px;
        }}
        .form-field input,
        .form-field textarea,
        .form-field select {{
            padding: 10px 14px;
            border: 1px solid #d1d5db;
            border-radius: 6px;
            font-size: 14px;
            color: #1a1a1a;
            background: #f9fafb;
            transition: border-color 0.2s, box-shadow 0.2s;
        }}
        .form-field input:focus,
        .form-field textarea:focus,
        .form-field select:focus {{
            outline: none;
            border-color: #4f46e5;
            box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.1);
            background: #fff;
        }}
        .form-field input[readonly],
        .form-field textarea[readonly] {{
            background: #fff;
            cursor: default;
        }}
        .form-field textarea {{
            min-height: 80px;
            resize: vertical;
        }}
        .form-field input[type="number"] {{
            font-family: 'SF Mono', Monaco, 'Cascadia Code', monospace;
        }}
        .form-field.currency input {{
            text-align: right;
        }}
        
        /* Line Items Table */
        .line-items-section {{
            padding: 24px 40px;
            border-bottom: 1px solid #e5e5e5;
        }}
        .line-items-section h2 {{
            font-size: 16px;
            font-weight: 600;
            color: #4f46e5;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #e5e5e5;
        }}
        .line-items-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 14px;
        }}
        .line-items-table thead {{
            background: #f3f4f6;
        }}
        .line-items-table th {{
            padding: 12px 16px;
            text-align: left;
            font-weight: 600;
            color: #374151;
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            border-bottom: 2px solid #e5e5e5;
        }}
        .line-items-table th.number,
        .line-items-table th.currency {{
            text-align: right;
        }}
        .line-items-table td {{
            padding: 12px 16px;
            border-bottom: 1px solid #e5e5e5;
            vertical-align: middle;
        }}
        .line-items-table td.number,
        .line-items-table td.currency {{
            text-align: right;
            font-family: 'SF Mono', Monaco, 'Cascadia Code', monospace;
        }}
        .line-items-table tbody tr:hover {{
            background: #f9fafb;
        }}
        .line-items-table .empty-row td {{
            padding: 40px 16px;
            text-align: center;
            color: #9ca3af;
            font-style: italic;
        }}
        
        /* Totals Section */
        .totals-section {{
            background: #f9fafb;
        }}
        .totals-grid {{
            display: flex;
            flex-direction: column;
            gap: 12px;
            max-width: 400px;
            margin-left: auto;
        }}
        .totals-row {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 8px 0;
        }}
        .totals-row.grand-total {{
            border-top: 2px solid #4f46e5;
            padding-top: 16px;
            margin-top: 8px;
        }}
        .totals-row label {{
            font-weight: 500;
            color: #374151;
        }}
        .totals-row.grand-total label {{
            font-weight: 700;
            font-size: 16px;
            color: #1a1a1a;
        }}
        .totals-row .value {{
            font-family: 'SF Mono', Monaco, 'Cascadia Code', monospace;
            font-weight: 600;
            color: #1a1a1a;
            min-width: 150px;
            text-align: right;
            padding: 8px 12px;
            background: #fff;
            border: 1px solid #d1d5db;
            border-radius: 6px;
        }}
        .totals-row.grand-total .value {{
            font-size: 18px;
            color: #4f46e5;
            background: #eef2ff;
            border-color: #4f46e5;
        }}
        
        /* Print styles */
        @media print {{
            body {{
                padding: 0;
            }}
            .document-form {{
                border: none;
                box-shadow: none;
            }}
            .form-field input,
            .form-field textarea {{
                border: none;
                background: transparent;
                padding: 4px 0;
            }}
        }}
    </style>
</head>
<body>
    <div class="document-form" data-doc-type="{doc_type}">
        <header class="form-header">
            <h1>{title}</h1>
            {template_name_html}
        </header>
'''.format(
        title=doc_title,
        doc_type=doc_type,
        template_name_html=f'<p class="template-name">{template_name}</p>' if template_name else ''
    ))
    
    # Track if we have line items to handle specially
    line_item_fields = []
    
    # Render each section
    for section_name, section_fields in sorted_sections:
        # Check if this is the Line Items section
        if section_name == 'Line Items':
            # Separate table field from column fields
            table_field = None
            column_fields = []
            for field in section_fields:
                if field.get('field_type') == 'table':
                    table_field = field
                elif field.get('key', '').startswith('item_'):
                    column_fields.append(field)
                else:
                    column_fields.append(field)
            
            # Render line items as a table
            html_parts.append(f'''
        <section class="line-items-section" data-section="{section_name}">
            <h2>{section_name}</h2>
            <table class="line-items-table" data-field-key="line_items">
                <thead>
                    <tr>''')
            
            # Define standard line item columns
            line_columns = [
                ('item_no', 'No.', 'number'),
                ('item_description', 'Description', 'text'),
                ('item_quantity', 'Qty', 'number'),
                ('item_unit', 'Unit', 'text'),
                ('item_unit_price', 'Unit Price', 'currency'),
                ('item_subtotal', 'Subtotal', 'currency')
            ]
            
            for col_key, col_label, col_type in line_columns:
                # Find matching field to get actual label
                matching_field = next((f for f in column_fields if f.get('key') == col_key), None)
                label = matching_field.get('label', col_label) if matching_field else col_label
                align_class = 'number' if col_type in ('number', 'currency') else ''
                html_parts.append(f'''
                        <th class="{align_class}" data-column-key="{col_key}">{label}</th>''')
            
            html_parts.append('''
                    </tr>
                </thead>
                <tbody>
                    <tr class="empty-row">
                        <td colspan="6">Line items will appear here when data is filled</td>
                    </tr>
                </tbody>
            </table>
        </section>''')
            continue
        
        # Check if this is the Totals section
        if section_name == 'Totals':
            html_parts.append(f'''
        <section class="form-section totals-section" data-section="{section_name}">
            <h2>{section_name}</h2>
            <div class="totals-grid">''')
            
            for field in section_fields:
                field_key = field.get('key', '')
                field_label = field.get('label', field_key)
                is_total = 'total' in field_key.lower() and 'sub' not in field_key.lower()
                row_class = 'totals-row grand-total' if is_total else 'totals-row'
                
                html_parts.append(f'''
                <div class="{row_class}" data-field-key="{field_key}">
                    <label>{field_label}</label>
                    <span class="value"></span>
                </div>''')
            
            html_parts.append('''
            </div>
        </section>''')
            continue
        
        # Regular section
        html_parts.append(f'''
        <section class="form-section" data-section="{section_name}">
            <h2>{section_name}</h2>
            <div class="fields-grid">''')
        
        for field in section_fields:
            field_key = field.get('key', '')
            field_label = field.get('label', field_key)
            field_type = field.get('field_type', 'text')
            required = field.get('required', False)
            
            # Determine input type and classes
            input_type = 'text'
            extra_class = ''
            full_width = False
            
            if field_type == 'number':
                input_type = 'number'
            elif field_type == 'date':
                input_type = 'date'
            elif field_type == 'currency':
                input_type = 'text'
                extra_class = 'currency'
            elif field_type == 'textarea':
                full_width = True
            elif field_type == 'table':
                continue  # Skip table fields in regular sections
            
            # Fields that should be full width
            if field_key in ('address', 'client_address', 'customer_address', 'company_address', 'project_name', 'remarks'):
                full_width = True
            
            field_class = 'form-field'
            if full_width:
                field_class += ' full-width'
            if extra_class:
                field_class += f' {extra_class}'
            
            required_html = '<span class="required">*</span>' if required else ''
            
            if field_type == 'textarea':
                html_parts.append(f'''
                <div class="{field_class}" data-field-key="{field_key}">
                    <label>{field_label}{required_html}</label>
                    <textarea placeholder="" data-field-type="{field_type}"></textarea>
                </div>''')
            else:
                html_parts.append(f'''
                <div class="{field_class}" data-field-key="{field_key}">
                    <label>{field_label}{required_html}</label>
                    <input type="{input_type}" value="" placeholder="" data-field-type="{field_type}" />
                </div>''')
        
        html_parts.append('''
            </div>
        </section>''')
    
    # Close HTML
    html_parts.append('''
    </div>
</body>
</html>''')
    
    return '\n'.join(html_parts)


def match_template_to_structure(pdf_structure: Dict, existing_templates: List[Dict]) -> Optional[Dict]:
    """
    Match a PDF structure to an existing template.
    Uses field matching (keys, labels, types) to find the best match.
    
    Args:
        pdf_structure: Structure extracted from PDF
        existing_templates: List of existing templates to match against
    
    Returns:
        Best matching template or None if no good match found
    """
    if not existing_templates:
        return None
    
    pdf_fields = {f.get('key', ''): f for f in pdf_structure.get('fields', [])}
    pdf_field_keys = set(pdf_fields.keys())
    
    best_match = None
    best_score = 0
    
    for template in existing_templates:
        template_fields = {f.get('key', ''): f for f in template.get('fields', [])}
        template_field_keys = set(template_fields.keys())
        
        # Calculate match score
        # Count matching field keys
        matching_keys = pdf_field_keys.intersection(template_field_keys)
        match_score = len(matching_keys) / max(len(pdf_field_keys), len(template_field_keys), 1)
        
        if match_score > best_score and match_score > 0.5:  # At least 50% match
            best_score = match_score
            best_match = template
    
    return best_match


def autofill_template(template: Dict, extracted_data: Dict) -> Dict:
    """
    Auto-fill a template with extracted data.
    Maps extracted data fields to template fields by key.
    Also fills the HTML skeleton with the extracted values.
    
    Args:
        template: Template structure with fields and layout_html
        extracted_data: Extracted data from PDF
    
    Returns:
        Filled template with values:
        {
            'template_id': '...',
            'fields': [
                {
                    'key': 'customer_name',
                    'label': 'Customer Name',
                    'value': 'ABC Company',  # Filled from extracted_data
                    'field_type': 'text',
                    ...
                },
                ...
            ],
            'layout_html': '...',  # HTML skeleton with values filled in
            'filled_at': '...'
        }
    """
    filled_fields = []
    template_fields = template.get('fields', [])
    
    # Create a mapping of extracted data (flatten nested structures)
    data_map = _flatten_dict(extracted_data)
    
    # Also keep track of values for filling HTML
    field_values = {}
    
    for field in template_fields:
        field_key = field.get('key', '')
        
        # Try to find matching value in extracted data
        value = None
        if field_key in data_map:
            value = data_map[field_key]
        else:
            # Try case-insensitive match
            for data_key, data_value in data_map.items():
                if data_key.lower() == field_key.lower():
                    value = data_value
                    break
        
        # Create filled field
        filled_field = field.copy()
        filled_field['value'] = value
        filled_fields.append(filled_field)
        
        # Store for HTML filling
        field_values[field_key] = value
    
    # Get the HTML skeleton and fill it with values
    html_skeleton = template.get('layout_html', '')
    filled_html = _fill_html_skeleton(html_skeleton, field_values, extracted_data)
    
    return {
        'template_id': template.get('id'),
        'template_name': template.get('name'),
        'doc_type': template.get('doc_type'),
        'fields': filled_fields,
        'layout_html': filled_html,  # HTML with values filled in
        'filled_at': None  # Will be set by caller
    }


def _fill_html_skeleton(html: str, field_values: Dict, raw_data: Dict) -> str:
    """
    Fill an HTML skeleton with extracted values.
    
    Args:
        html: HTML skeleton with data-field-key attributes
        field_values: Dictionary of field_key -> value
        raw_data: Original extracted data (for line items, etc.)
    
    Returns:
        HTML with values filled into the appropriate fields
    """
    import re
    import html as html_module
    
    if not html:
        return html
    
    def format_value(value, field_type: str = 'text') -> str:
        """Format a value for display based on field type."""
        if value is None:
            return ''
        if isinstance(value, (int, float)):
            if field_type == 'currency':
                return f"{value:,.2f}"
            elif field_type == 'number':
                if isinstance(value, float) and value == int(value):
                    return str(int(value))
                return str(value)
        return html_module.escape(str(value))
    
    # Fill regular input fields
    # Pattern: <input ... data-field-key="key" ... value="" ...>
    def replace_input(match):
        full_match = match.group(0)
        field_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not field_key_match:
            return full_match
        
        field_key = field_key_match.group(1)
        value = field_values.get(field_key)
        
        # Get field type if available
        field_type_match = re.search(r'data-field-type="([^"]+)"', full_match)
        field_type = field_type_match.group(1) if field_type_match else 'text'
        
        formatted_value = format_value(value, field_type)
        
        # Replace value="" with value="actual_value"
        new_match = re.sub(r'value="[^"]*"', f'value="{formatted_value}"', full_match)
        return new_match
    
    # Match input elements within form-field divs
    html = re.sub(
        r'<input[^>]+data-field-key="[^"]+"[^>]*>',
        replace_input,
        html
    )
    
    # Also handle inputs inside divs with data-field-key
    def replace_div_input(match):
        full_match = match.group(0)
        div_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not div_key_match:
            return full_match
        
        field_key = div_key_match.group(1)
        value = field_values.get(field_key)
        
        # Find and update input value within this div
        def update_input(input_match):
            input_tag = input_match.group(0)
            field_type_match = re.search(r'data-field-type="([^"]+)"', input_tag)
            field_type = field_type_match.group(1) if field_type_match else 'text'
            formatted_value = format_value(value, field_type)
            return re.sub(r'value="[^"]*"', f'value="{formatted_value}"', input_tag)
        
        return re.sub(r'<input[^>]*>', update_input, full_match)
    
    html = re.sub(
        r'<div[^>]+data-field-key="[^"]+"[^>]*>.*?</div>',
        replace_div_input,
        html,
        flags=re.DOTALL
    )
    
    # Fill textarea elements
    def replace_textarea(match):
        full_match = match.group(0)
        field_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not field_key_match:
            return full_match
        
        field_key = field_key_match.group(1)
        value = field_values.get(field_key)
        formatted_value = format_value(value)
        
        # Replace empty textarea with one containing the value
        return re.sub(r'(<textarea[^>]*>)(</textarea>)', rf'\1{formatted_value}\2', full_match)
    
    html = re.sub(
        r'<div[^>]+data-field-key="[^"]+"[^>]*>.*?<textarea[^>]*></textarea>.*?</div>',
        replace_textarea,
        html,
        flags=re.DOTALL
    )
    
    # Fill totals section spans
    def replace_totals_value(match):
        full_match = match.group(0)
        field_key_match = re.search(r'data-field-key="([^"]+)"', full_match)
        if not field_key_match:
            return full_match
        
        field_key = field_key_match.group(1)
        value = field_values.get(field_key)
        formatted_value = format_value(value, 'currency')
        
        # Replace empty span.value with the actual value
        return re.sub(r'(<span class="value">)[^<]*(</span>)', rf'\1{formatted_value}\2', full_match)
    
    html = re.sub(
        r'<div[^>]+class="totals-row[^"]*"[^>]+data-field-key="[^"]+"[^>]*>.*?</div>',
        replace_totals_value,
        html,
        flags=re.DOTALL
    )
    
    # Fill line items table
    line_items = raw_data.get('line_items', [])
    if line_items:
        # Build table rows HTML
        rows_html = ''
        for item in line_items:
            rows_html += '''
                    <tr>'''
            
            # Standard columns
            columns = [
                ('line_no', 'number'),
                ('description', 'text'),
                ('quantity', 'number'),
                ('unit', 'text'),
                ('unit_price_mop', 'currency'),
                ('subtotal_mop', 'currency')
            ]
            
            for col_key, col_type in columns:
                value = item.get(col_key, '')
                formatted = format_value(value, col_type)
                align_class = 'number' if col_type == 'number' else ('currency' if col_type == 'currency' else '')
                rows_html += f'''
                        <td class="{align_class}">{formatted}</td>'''
            
            rows_html += '''
                    </tr>'''
        
        # Replace the empty-row placeholder with actual rows
        html = re.sub(
            r'<tbody>\s*<tr class="empty-row">.*?</tr>\s*</tbody>',
            f'<tbody>{rows_html}\n                </tbody>',
            html,
            flags=re.DOTALL
        )
    
    return html


def _flatten_dict(data: Dict, parent_key: str = '', sep: str = '_') -> Dict:
    """
    Flatten a nested dictionary.
    Example: {'customer': {'name': 'ABC'}} -> {'customer_name': 'ABC'}
    """
    items = []
    for k, v in data.items():
        new_key = f"{parent_key}{sep}{k}" if parent_key else k
        if isinstance(v, dict):
            items.extend(_flatten_dict(v, new_key, sep=sep).items())
        elif isinstance(v, list):
            # Handle lists (e.g., line_items)
            for i, item in enumerate(v):
                if isinstance(item, dict):
                    items.extend(_flatten_dict(item, f"{new_key}_{i}", sep=sep).items())
                else:
                    items.append((f"{new_key}_{i}", item))
        else:
            items.append((new_key, v))
    return dict(items)
