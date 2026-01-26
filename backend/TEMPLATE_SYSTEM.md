# Template Extraction and Autofill System

## Overview

This system implements a **template-based approach** where:
1. **Extract template structure** from PDFs (headers/fields only, no values)
2. **Store templates** in database for reuse
3. **Extract data** from PDFs
4. **Auto-fill templates** with extracted data

## How It Works

### 1. Template Extraction (`/api/extract/template`)

Upload a PDF to extract its **structure** (not values):
- Identifies field names/headers
- Determines field types (text, number, date, currency, etc.)
- Groups fields into sections
- Stores as reusable template

**Example Request:**
```bash
POST /api/extract/template
FormData:
  - file: example_quotation.pdf
  - doc_type: quotation
  - company_id: company_123
  - template_name: "My Quotation Template" (optional)
```

**Response:**
```json
{
  "success": true,
  "template": {
    "id": "tpl_001",
    "company_id": "company_123",
    "doc_type": "quotation",
    "name": "My Quotation Template",
    "fields": [
      {
        "id": "fld_001",
        "key": "customer_name",
        "label": "Customer Name",
        "source_header": "Bill To",
        "field_type": "text",
        "required": true,
        "section": "Customer",
        "order_index": 1
      },
      ...
    ],
    "layout_html": "..."
  }
}
```

### 2. Get Templates (`/api/templates`)

List all templates for a company:
```bash
GET /api/templates?company_id=company_123&doc_type=quotation
```

### 3. Autofill (`/api/autofill`)

Upload a PDF, extract data, and auto-fill a matching template:

**Example Request:**
```bash
POST /api/autofill
FormData:
  - file: new_quotation.pdf
  - template_id: tpl_001 (optional - will auto-match if not provided)
  - company_id: company_123
  - doc_type: quotation
```

**Response:**
```json
{
  "success": true,
  "template": {
    "template_id": "tpl_001",
    "template_name": "My Quotation Template",
    "fields": [
      {
        "key": "customer_name",
        "label": "Customer Name",
        "value": "ABC Company",  // Auto-filled!
        "field_type": "text",
        ...
      },
      ...
    ],
    "layout_html": "...",
    "filled_at": "2026-01-26T10:30:00Z"
  },
  "html": "..."
}
```

## Database Schema

### Templates Table
- `id` - Template ID
- `company_id` - Company identifier
- `doc_type` - Document type (quotation, invoice, etc.)
- `name` - Template name
- `layout_html` - HTML layout/structure
- `layout_json` - JSON layout (optional)
- `created_at` - Creation timestamp

### Template Fields Table
- `id` - Field ID
- `template_id` - Foreign key to templates
- `key` - Canonical key (e.g., `customer_name`)
- `label` - UI label (e.g., "Customer Name")
- `source_header` - Original PDF header text
- `field_type` - Type (text, number, date, currency, etc.)
- `required` - Whether field is required
- `order_index` - Display order
- `section` - Section/group name

## Workflow

### Creating a Template
1. Upload a sample PDF
2. System extracts structure (headers/fields)
3. Template saved to database
4. Template appears in Library

### Using Autofill
1. Upload a new PDF
2. System extracts data from PDF
3. System matches PDF structure to existing template
4. System auto-fills template with extracted data
5. User can review/edit filled template
6. Generate new document from filled template

## Key Functions

### `extract_template_structure(pdf_path, doc_type)`
Extracts only structure (headers/fields) from PDF, no values.

### `match_template_to_structure(pdf_structure, existing_templates)`
Matches a PDF structure to the best existing template (by field matching).

### `autofill_template(template, extracted_data)`
Fills a template with extracted data values.

### `create_template_from_structure(company_id, structure, name)`
Creates a new template in database from extracted structure.

## File Storage

Currently uses JSON file storage (`templates_db.json`) for MVP.
In production, replace with:
- PostgreSQL with JSONB
- MongoDB
- Other database systems

## Integration with Frontend

The Library page should:
1. Show list of templates (from `/api/templates`)
2. Allow creating new templates (via `/api/extract/template`)
3. Allow using templates (via `/api/autofill`)
4. Show filled templates with values
