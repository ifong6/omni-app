"""
HTML Sanitization Utility
Sanitizes HTML content from PDF conversions to prevent XSS attacks and ensure safe rendering.
"""
import json
import re
from pathlib import Path
from typing import Optional
import bleach
from bleach.css_sanitizer import CSSSanitizer


# *------------------------------------------------------* #
# *------- Configurations and Initializations -------* #
# *------------------------------------------------------* #

# Load sanitization configuration
_config_path = Path(__file__).parent / "html_sanitizer_config.json"

try:
    with open(_config_path, 'r', encoding='utf-8') as f:
        SANITIZATION_CONFIG = json.load(f)
except FileNotFoundError:
    # Fallback configuration if file doesn't exist
    SANITIZATION_CONFIG = {
        "allowed_tags": ["html", "head", "meta", "title", "style", "body", "div", "span", "p", "br", 
                        "h1", "h2", "h3", "h4", "h5", "h6", "table", "thead", "tbody", "tfoot", 
                        "tr", "th", "td", "ul", "ol", "li", "strong", "em", "b", "i", "u", "s"],
        "allowed_attributes": {"global": ["class", "id", "lang", "dir"]},
        "allowed_styles": ["color", "background-color", "font-family", "font-size", "text-align"],
        "sanitization_rules": {"max_html_length": 5000000}
    }


# *--------------------------------------------------* #
# *----------------- Core Logic -----------------* #
# *--------------------------------------------------* #

def sanitize_html(html_content: str, max_length: Optional[int] = None) -> str:
    """
    Sanitize HTML content from PDF conversion.
    
    This function:
    - Removes dangerous tags (script, iframe, etc.)
    - Removes dangerous attributes (onclick, href, src, etc.)
    - Sanitizes inline CSS styles
    - Removes HTML comments
    - Enforces maximum length
    
    Args:
        html_content: Raw HTML string to sanitize
        max_length: Maximum allowed HTML length (defaults to config value)
    
    Returns:
        Sanitized HTML string safe for rendering
    """
    if not html_content:
        return ""
    
    # Check maximum length
    rules = SANITIZATION_CONFIG.get("sanitization_rules", {})
    max_len = max_length or rules.get("max_html_length", 5000000)
    
    if len(html_content) > max_len:
        raise ValueError(f"HTML content exceeds maximum length of {max_len} characters")
    
    # Remove HTML comments if configured
    if rules.get("remove_comments", True):
        html_content = re.sub(r'<!--.*?-->', '', html_content, flags=re.DOTALL)
    
    # Get allowed tags and attributes
    allowed_tags = SANITIZATION_CONFIG.get("allowed_tags", [])
    allowed_attributes = _build_allowed_attributes()
    
    # Create CSS sanitizer
    css_sanitizer = _create_css_sanitizer()
    
    # Sanitize HTML using bleach
    sanitized = bleach.clean(
        html_content,
        tags=allowed_tags,
        attributes=allowed_attributes,
        css_sanitizer=css_sanitizer,
        strip=True,  # Remove tags not in allowed_tags
        strip_comments=True,
    )
    
    # Additional cleanup: remove any remaining dangerous patterns
    # Remove javascript: and data: protocols that might have slipped through
    forbidden_protocols = SANITIZATION_CONFIG.get("forbidden_protocols", [])
    for protocol in forbidden_protocols:
        sanitized = re.sub(
            rf'{re.escape(protocol)}[^\\s"\\'<>]*',
            '',
            sanitized,
            flags=re.IGNORECASE
        )
    
    # Normalize whitespace if configured
    if rules.get("normalize_whitespace", True):
        # Replace multiple whitespace with single space (but preserve newlines in pre/code)
        sanitized = re.sub(r'[ \t]+', ' ', sanitized)
        # Remove leading/trailing whitespace from lines
        lines = sanitized.split('\n')
        sanitized = '\n'.join(line.strip() for line in lines)
    
    return sanitized


def validate_html(html_content: str) -> dict:
    """
    Validate HTML content and return validation results.
    
    Args:
        html_content: HTML string to validate
    
    Returns:
        Dictionary with validation results:
        {
            "is_valid": bool,
            "warnings": [str],
            "errors": [str],
            "stats": {
                "length": int,
                "tag_count": int,
                "dangerous_patterns_found": int
            }
        }
    """
    result = {
        "is_valid": True,
        "warnings": [],
        "errors": [],
        "stats": {
            "length": len(html_content) if html_content else 0,
            "tag_count": len(re.findall(r'<[^>]+>', html_content)) if html_content else 0,
            "dangerous_patterns_found": 0
        }
    }
    
    if not html_content:
        result["warnings"].append("HTML content is empty")
        return result
    
    # Check for dangerous tags
    forbidden_tags = SANITIZATION_CONFIG.get("forbidden_tags", [])
    for tag in forbidden_tags:
        # Remove brackets and attributes for matching
        pattern = rf'<{re.escape(tag.replace("[", "").replace("]", ""))}[^>]*>'
        if re.search(pattern, html_content, re.IGNORECASE):
            result["errors"].append(f"Forbidden tag found: {tag}")
            result["is_valid"] = False
            result["stats"]["dangerous_patterns_found"] += 1
    
    # Check for dangerous attributes
    forbidden_attrs = SANITIZATION_CONFIG.get("forbidden_attributes", [])
    for attr in forbidden_attrs:
        pattern = rf'{re.escape(attr)}\\s*='
        if re.search(pattern, html_content, re.IGNORECASE):
            result["errors"].append(f"Forbidden attribute found: {attr}")
            result["is_valid"] = False
            result["stats"]["dangerous_patterns_found"] += 1
    
    # Check for dangerous protocols
    forbidden_protocols = SANITIZATION_CONFIG.get("forbidden_protocols", [])
    for protocol in forbidden_protocols:
        if protocol.lower() in html_content.lower():
            result["errors"].append(f"Forbidden protocol found: {protocol}")
            result["is_valid"] = False
            result["stats"]["dangerous_patterns_found"] += 1
    
    # Check length
    max_len = SANITIZATION_CONFIG.get("sanitization_rules", {}).get("max_html_length", 5000000)
    if len(html_content) > max_len:
        result["errors"].append(f"HTML exceeds maximum length: {len(html_content)} > {max_len}")
        result["is_valid"] = False
    
    return result



# *---------------------------------------------------* #
# *----------------- Private Helpers -----------------* #
# *---------------------------------------------------* #

def _build_allowed_attributes() -> dict:
    """
    Build the allowed attributes dictionary for bleach from config.
    
    Returns:
        Dictionary mapping tags to lists of allowed attributes
    """
    allowed_attrs = {}
    global_attrs = SANITIZATION_CONFIG.get("allowed_attributes", {}).get("global", [])
    
    # Add global attributes to all tags
    for tag in SANITIZATION_CONFIG.get("allowed_tags", []):
        allowed_attrs[tag] = global_attrs.copy()
    
    # Add tag-specific attributes
    tag_attrs = SANITIZATION_CONFIG.get("allowed_attributes", {})
    for tag, attrs in tag_attrs.items():
        if tag != "global":
            if tag in allowed_attrs:
                allowed_attrs[tag].extend(attrs)
            else:
                allowed_attrs[tag] = attrs
    
    # Add style attribute to tags that support it
    style_tags = ["div", "span", "p", "h1", "h2", "h3", "h4", "h5", "h6", "table", "th", "td"]
    for tag in style_tags:
        if tag in allowed_attrs and "style" not in allowed_attrs[tag]:
            allowed_attrs[tag].append("style")
    
    return allowed_attrs


def _create_css_sanitizer() -> CSSSanitizer:
    """
    Create a CSS sanitizer based on configuration.
    
    Returns:
        CSSSanitizer instance with configured rules
    """
    allowed_css = SANITIZATION_CONFIG.get("css_sanitization", {}).get("allowed_properties", [])
    return CSSSanitizer(allowed_css_properties=allowed_css)


# *---------------------------------------------------* #
# *----------------- Main Execution -----------------* #
# *---------------------------------------------------* #

if __name__ == "__main__":
    # Test sanitization
    test_html = """
    <html>
    <head><title>Test</title></head>
    <body>
        <h1>Hello World</h1>
        <p style="color: red;">This is a test</p>
        <script>alert('XSS')</script>
        <div onclick="evil()">Click me</div>
    </body>
    </html>
    """
    
    print("Original HTML:")
    print(test_html)
    print("\n" + "="*50 + "\n")
    
    sanitized = sanitize_html(test_html)
    print("Sanitized HTML:")
    print(sanitized)
    print("\n" + "="*50 + "\n")
    
    validation = validate_html(test_html)
    print("Validation Results:")
    print(json.dumps(validation, indent=2))
