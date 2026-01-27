"""
Flask API server for document conversion
"""
import os
import tempfile
from pathlib import Path
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS
from werkzeug.utils import secure_filename

from quote import extract_quotation
from template_extractor import extract_template_structure, match_template_to_structure, autofill_template
from template_db import (
    create_template_from_structure,
    get_templates_by_company,
    get_template_with_fields,
    delete_template
)

app = Flask(__name__)
CORS(app)  # Enable CORS for frontend requests

# Configuration
UPLOAD_FOLDER = tempfile.gettempdir()
ALLOWED_EXTENSIONS = {'pdf'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/api/convert/quotation', methods=['POST'])
def convert_to_quotation():
    """
    Convert uploaded PDF to quotation format
    """
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({'error': 'Only PDF files are allowed'}), 400
    
    # Save uploaded file to temporary location
    filename = secure_filename(file.filename)
    temp_path = Path(UPLOAD_FOLDER) / filename
    
    try:
        file.save(str(temp_path))
        
        # Extract quotation data (now includes HTML if available)
        result = extract_quotation(temp_path)
        
        return jsonify({
            'success': True,
            'data': result.get('data', result),  # Backward compatible
            'html': result.get('html', None)  # HTML content from PDF
        }), 200
        
    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404
    except Exception as e:
        return jsonify({'error': f'Extraction failed: {str(e)}'}), 500
    finally:
        # Clean up temporary file
        if temp_path.exists():
            temp_path.unlink()

@app.route('/api/extract/template', methods=['POST'])
def extract_template():
    """
    Extract template structure (headers/fields) from PDF.
    Creates a reusable template without storing actual values.
    """
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    doc_type = request.form.get('doc_type', 'quotation')
    company_id = request.form.get('company_id', 'default')
    template_name = request.form.get('template_name')
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({'error': 'Only PDF files are allowed'}), 400
    
    filename = secure_filename(file.filename)
    temp_path = Path(UPLOAD_FOLDER) / filename
    
    try:
        file.save(str(temp_path))
        
        # Extract template structure
        structure = extract_template_structure(temp_path, doc_type=doc_type)
        
        # Create template in database
        template = create_template_from_structure(
            company_id=company_id,
            structure=structure,
            name=template_name
        )
        
        return jsonify({
            'success': True,
            'template': template
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Template extraction failed: {str(e)}'}), 500
    finally:
        if temp_path.exists():
            temp_path.unlink()

@app.route('/api/templates', methods=['GET'])
def get_templates():
    """Get all templates for a company"""
    company_id = request.args.get('company_id', 'default')
    doc_type = request.args.get('doc_type')  # Optional filter
    
    templates = get_templates_by_company(company_id, doc_type)
    
    return jsonify({
        'success': True,
        'templates': templates
    }), 200

@app.route('/api/templates/<template_id>', methods=['GET'])
def get_template(template_id):
    """Get a specific template with fields"""
    template = get_template_with_fields(template_id)
    
    if not template:
        return jsonify({'error': 'Template not found'}), 404
    
    return jsonify({
        'success': True,
        'template': template
    }), 200

@app.route('/api/templates/<template_id>', methods=['DELETE'])
def remove_template(template_id):
    """Delete a template"""
    try:
        delete_template(template_id)
        return jsonify({'success': True}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/autofill', methods=['POST'])
def autofill():
    """
    Auto-fill a template with extracted data.
    Matches PDF to template and fills it with extracted values.
    """
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    template_id = request.form.get('template_id')  # Optional: use specific template
    company_id = request.form.get('company_id', 'default')
    doc_type = request.form.get('doc_type', 'quotation')
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({'error': 'Only PDF files are allowed'}), 400
    
    filename = secure_filename(file.filename)
    temp_path = Path(UPLOAD_FOLDER) / filename
    
    try:
        file.save(str(temp_path))
        
        # Extract data from PDF
        extraction_result = extract_quotation(temp_path)
        extracted_data = extraction_result.get('data', {})
        
        # Get template
        if template_id:
            template = get_template_with_fields(template_id)
            if not template:
                return jsonify({'error': 'Template not found'}), 404
        else:
            # Extract structure and match to existing templates
            structure = extract_template_structure(temp_path, doc_type=doc_type)
            existing_templates = get_templates_by_company(company_id, doc_type)
            matched_template = match_template_to_structure(structure, existing_templates)
            
            if not matched_template:
                return jsonify({
                    'error': 'No matching template found',
                    'suggestion': 'Create a template first using /api/extract/template'
                }), 404
            
            template = matched_template
        
        # Auto-fill template with extracted data
        # This fills both the fields and the HTML skeleton with values
        filled_template = autofill_template(template, extracted_data)
        filled_template['filled_at'] = datetime.utcnow().isoformat() + 'Z'
        
        # Return the filled HTML skeleton (not the raw PDF HTML)
        # The filled_template['layout_html'] now contains the skeleton with values filled in
        return jsonify({
            'success': True,
            'template': filled_template,
            'html': filled_template.get('layout_html'),  # Return the filled HTML skeleton
            'extracted_data': extracted_data  # Return raw extracted data for editing (includes line_items)
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Autofill failed: {str(e)}'}), 500
    finally:
        if temp_path.exists():
            temp_path.unlink()

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({'status': 'ok'}), 200

if __name__ == '__main__':
    app.run(debug=True, port=5000)
