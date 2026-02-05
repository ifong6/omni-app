from typing import Optional, Tuple, Dict, Any, List
try:
    from feature.template_engine.core.constants import VALID_DOC_TYPES
except ImportError:
    # Fallback for localized testing
    VALID_DOC_TYPES = ["quotation", "purchase_order", "invoice"]

import re
from bs4 import BeautifulSoup

class ValidationService:
    def validate_doc_type(
        self, 
        doc_type: str
    ) -> Tuple[Optional[Dict[str, Any]], int]:
        """Validate doc_type before processing."""
        if doc_type not in VALID_DOC_TYPES:
            return {"error": f"Invalid doc_type: {doc_type}. Valid: {VALID_DOC_TYPES}"}, 400
        
        return None, 200
    
    def validate_template_structure(
        self,
        layout_html: str,
        fields: list,
        doc_type: str = "quotation"
    ) -> Tuple[Optional[Dict[str, Any]], int]:
        """
        Modified for High-Fidelity Templates:
        - Increased character limits (Professional CSS adds significant length).
        - ALLOWS absolute positioning and pixel coordinates.
        - Relaxes data anchoring (Warns instead of failing).
        """
        errors = []
        
        # 1. Character count check
        # High-fidelity templates with modern design usually fall between 20k-50k
        CHAR_LIMIT = 60000 
        if len(layout_html) > CHAR_LIMIT:
            errors.append(f"Layout HTML exceeds {CHAR_LIMIT} character limit: {len(layout_html)}")
        
        # 2. HTML structure completeness check
        try:
            soup = BeautifulSoup(layout_html, 'html.parser')
            if not soup.find('html'):
                errors.append("HTML missing <html> tag")
            if not soup.find('head'):
                errors.append("HTML missing <head> tag")
            if not soup.find('body'):
                errors.append("HTML missing <body> tag")
        except Exception as e:
            errors.append(f"HTML parsing failed: {str(e)}")
        
        # 3. CSS policy check (RELAXED)
        # We no longer block absolute positioning because high-fidelity 
        # PDF replication requires coordinates.
        
        # 4. Data anchoring validation (RELAXED)
        field_keys = set()
        for field in fields:
            key = field.get('key', '') if isinstance(field, dict) else getattr(field, 'key', '')
            if key:
                field_keys.add(key)
            else:
                errors.append("Field 'key' cannot be empty")
        
        # We check for data-field-keys but we only WARN in logs for now, 
        # as high-fidelity templates focus on visual fidelity first.
        data_field_keys_in_html = set()
        try:
            soup = BeautifulSoup(layout_html, 'html.parser')
            elements = soup.find_all(attrs={"data-field-key": True})
            for el in elements:
                data_field_keys_in_html.add(el.get("data-field-key"))
        except Exception:
            pass

        unanchored = field_keys - data_field_keys_in_html
        if unanchored:
            # We don't block the request, but we log the issue.
            # In a production "Autofill" scenario, these fields won't update visually.
            print(f"[Validation Warning] Fields not anchored in HTML: {list(unanchored)}")
        
        if errors:
            return {"error": "Validation failed", "details": errors}, 400
        
        return None, 200
    
    def validate_token_limits(
        self,
        extract_payload: Dict[str, Any]
    ) -> Tuple[Optional[Dict[str, Any]], int]:
        """Enforces character/token limits for API safety."""
        text_content = str(extract_payload)
        char_count = len(text_content)
        
        # Estimate: 1 token approx 4 chars
        estimated_tokens = char_count / 4
        
        LIMIT_THRESHOLD = 50000 # Increased for higher accuracy extraction
        
        if estimated_tokens > LIMIT_THRESHOLD:
            return {
                "error": "Document content too large for AI context limits",
                "estimated_tokens": estimated_tokens
            }, 413
        
        return None, 200