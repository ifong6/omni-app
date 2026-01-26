"""
Template Database Models and Operations
Manages templates and template_fields tables as described in the supervisor's schema.
"""
import json
from datetime import datetime
from typing import List, Dict, Optional
from pathlib import Path

# For MVP, we'll use JSON file storage
# In production, replace with actual database (PostgreSQL, MongoDB, etc.)
TEMPLATES_DB_PATH = Path(__file__).parent / "templates_db.json"

def _load_db() -> Dict:
    """Load templates database from JSON file"""
    if TEMPLATES_DB_PATH.exists():
        with open(TEMPLATES_DB_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {
        'templates': [],
        'template_fields': []
    }

def _save_db(data: Dict):
    """Save templates database to JSON file"""
    with open(TEMPLATES_DB_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def create_template(
    company_id: str,
    doc_type: str,
    name: str,
    layout_html: Optional[str] = None,
    layout_json: Optional[Dict] = None
) -> Dict:
    """
    Create a new template.
    
    Args:
        company_id: Company identifier
        doc_type: Document type (quotation, invoice, etc.)
        name: Template name
        layout_html: HTML layout (optional)
        layout_json: JSON layout structure (optional)
    
    Returns:
        Created template dict with id
    """
    db = _load_db()
    
    # Generate ID
    template_id = f"tpl_{len(db['templates']) + 1:03d}"
    
    template = {
        'id': template_id,
        'company_id': company_id,
        'doc_type': doc_type,
        'name': name,
        'layout_html': layout_html,
        'layout_json': layout_json,
        'created_at': datetime.utcnow().isoformat() + 'Z'
    }
    
    db['templates'].append(template)
    _save_db(db)
    
    return template

def add_template_fields(template_id: str, fields: List[Dict]):
    """
    Add fields to a template.
    
    Args:
        template_id: Template ID
        fields: List of field definitions
    """
    db = _load_db()
    
    # Remove existing fields for this template
    db['template_fields'] = [
        f for f in db['template_fields'] 
        if f.get('template_id') != template_id
    ]
    
    # Add new fields
    for idx, field in enumerate(fields):
        field_id = f"fld_{len(db['template_fields']) + idx + 1:03d}"
        template_field = {
            'id': field_id,
            'template_id': template_id,
            'key': field.get('key', ''),
            'label': field.get('label', ''),
            'source_header': field.get('source_header'),
            'field_type': field.get('field_type', 'text'),
            'required': field.get('required', False),
            'order_index': field.get('order_index', idx),
            'section': field.get('section')
        }
        db['template_fields'].append(template_field)
    
    _save_db(db)

def get_template(template_id: str) -> Optional[Dict]:
    """Get a template by ID"""
    db = _load_db()
    for template in db['templates']:
        if template['id'] == template_id:
            return template
    return None

def get_template_with_fields(template_id: str) -> Optional[Dict]:
    """Get a template with its fields"""
    template = get_template(template_id)
    if not template:
        return None
    
    db = _load_db()
    fields = [
        f for f in db['template_fields']
        if f.get('template_id') == template_id
    ]
    fields.sort(key=lambda x: x.get('order_index', 0))
    
    template['fields'] = fields
    return template

def get_templates_by_company(company_id: str, doc_type: Optional[str] = None) -> List[Dict]:
    """
    Get all templates for a company, optionally filtered by doc_type.
    
    Args:
        company_id: Company identifier
        doc_type: Optional document type filter
    
    Returns:
        List of templates with their fields
    """
    db = _load_db()
    
    templates = [
        t for t in db['templates']
        if t.get('company_id') == company_id
        and (doc_type is None or t.get('doc_type') == doc_type)
    ]
    
    # Add fields to each template
    for template in templates:
        fields = [
            f for f in db['template_fields']
            if f.get('template_id') == template['id']
        ]
        fields.sort(key=lambda x: x.get('order_index', 0))
        template['fields'] = fields
    
    return templates

def delete_template(template_id: str):
    """Delete a template and its fields"""
    db = _load_db()
    db['templates'] = [t for t in db['templates'] if t['id'] != template_id]
    db['template_fields'] = [f for f in db['template_fields'] if f.get('template_id') != template_id]
    _save_db(db)

def create_template_from_structure(
    company_id: str,
    structure: Dict,
    name: Optional[str] = None
) -> Dict:
    """
    Create a template from extracted structure.
    
    Args:
        company_id: Company identifier
        structure: Template structure from extract_template_structure()
        name: Optional template name (auto-generated if not provided)
    
    Returns:
        Created template with fields
    """
    doc_type = structure.get('doc_type', 'quotation')
    if not name:
        name = f"{doc_type.title()} Template v1"
    
    # Create template
    template = create_template(
        company_id=company_id,
        doc_type=doc_type,
        name=name,
        layout_html=structure.get('layout_html')
    )
    
    # Add fields
    fields = structure.get('fields', [])
    add_template_fields(template['id'], fields)
    
    return get_template_with_fields(template['id'])
