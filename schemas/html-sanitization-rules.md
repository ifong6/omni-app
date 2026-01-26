# HTML Sanitization Rules

This document defines the HTML sanitization rules and allowed tags for PDF-converted HTML content.

## Overview

All HTML content extracted from PDFs is sanitized before storage or display to prevent:
- Cross-Site Scripting (XSS) attacks
- Code injection
- Malicious script execution
- Data exfiltration

## Allowed HTML Tags

The following HTML tags are allowed in sanitized content:

### Document Structure
- `html`, `head`, `body`
- `meta` (with charset, name, content attributes)
- `title`

### Text Formatting
- `p`, `br`, `hr`
- `h1`, `h2`, `h3`, `h4`, `h5`, `h6`
- `strong`, `em`, `b`, `i`, `u`, `s`, `strike`
- `sub`, `sup`
- `blockquote`, `pre`, `code`

### Layout & Structure
- `div`, `span`
- `section`, `article`, `header`, `footer`, `main`, `aside`, `nav`

### Lists
- `ul`, `ol`, `li`

### Tables
- `table`, `thead`, `tbody`, `tfoot`
- `tr`, `th`, `td`

### Styling
- `style` (for CSS stylesheets)

## Allowed Attributes

### Global Attributes (available on all tags)
- `class` - CSS class names
- `id` - Element identifier
- `lang` - Language code
- `dir` - Text direction (ltr/rtl)

### Tag-Specific Attributes

#### Meta Tags
- `charset` - Character encoding
- `name` - Meta name
- `content` - Meta content
- `http-equiv` - HTTP equivalent

#### Table Elements
- `border`, `cellpadding`, `cellspacing`, `width` (on `table`)
- `colspan`, `rowspan`, `scope`, `align`, `valign` (on `th`, `td`)

#### Styling Elements
- `style` - Inline CSS (on `div`, `span`, `p`, `h1-h6`)

## Allowed CSS Properties

The following CSS properties are allowed in inline styles:

### Typography
- `color`, `font-family`, `font-size`, `font-weight`, `font-style`
- `text-align`, `text-decoration`, `line-height`

### Spacing
- `margin`, `margin-top`, `margin-bottom`, `margin-left`, `margin-right`
- `padding`, `padding-top`, `padding-bottom`, `padding-left`, `padding-right`

### Borders
- `border`, `border-top`, `border-bottom`, `border-left`, `border-right`
- `border-width`, `border-style`, `border-color`

### Layout
- `width`, `height`, `max-width`, `max-height`, `min-width`, `min-height`
- `display`, `flex`, `flex-direction`, `justify-content`, `align-items`, `gap`
- `grid`, `grid-template-columns`, `grid-template-rows`, `grid-gap`

### Visual Effects
- `background-color`, `box-shadow`, `border-radius`, `opacity`

## Forbidden Tags

The following tags are **completely removed** from HTML:

- `script` - JavaScript execution
- `iframe` - Embedded content
- `object`, `embed` - Plugin content
- `form`, `input`, `button`, `select`, `textarea` - Form elements
- `link` - External resource loading
- `base` - Base URL manipulation
- `frame`, `frameset` - Frame elements
- `applet` - Java applets

## Forbidden Attributes

The following attributes are **removed** from all tags:

### Event Handlers (all `on*` attributes)
- `onclick`, `onerror`, `onload`, `onmouseover`, `onmouseout`
- `onfocus`, `onblur`, `onchange`, `onsubmit`, `onreset`
- `onselect`, `onkeydown`, `onkeyup`, `onkeypress`

### Resource Loading
- `href` - Links to external resources
- `src` - External resource sources
- `action` - Form submission targets

### Data Attributes
- `data-*` - All data attributes (prevents data exfiltration)

## Forbidden Protocols

The following URL protocols are **blocked**:

- `javascript:` - JavaScript execution
- `vbscript:` - VBScript execution
- `data:` - Data URIs (potential XSS vector)
- `file:` - Local file access

## Forbidden CSS Properties

The following CSS properties are **removed**:

- `expression()` - IE expression (code execution)
- `javascript:` - JavaScript in CSS
- `vbscript:` - VBScript in CSS
- `behavior` - IE behaviors
- `binding` - XBL bindings
- `-moz-binding` - Mozilla bindings

## Sanitization Rules

### Content Processing
- **Remove HTML comments**: All `<!-- -->` comments are stripped
- **Strip forbidden tags**: Tags not in the allowed list are removed (content preserved)
- **Strip forbidden attributes**: Attributes not in the allowed list are removed
- **Normalize whitespace**: Multiple spaces collapsed, line trimming applied
- **Preserve entities**: HTML entities (`&amp;`, `&lt;`, etc.) are preserved

### Length Limits
- **Maximum HTML length**: 5,000,000 characters (configurable)
- Content exceeding this limit will raise an error

### CSS Sanitization
- Inline `style` attributes are parsed and sanitized
- Only allowed CSS properties are preserved
- Forbidden CSS values (like `expression()`, `javascript:`) are removed
- CSS property values are validated

## Security Considerations

### XSS Prevention
- All script tags and event handlers are removed
- JavaScript protocols are blocked
- Data attributes are removed to prevent data exfiltration

### Content Security
- External resource loading (`href`, `src`) is blocked
- Form elements are removed to prevent CSRF
- Iframe and embed tags are removed

### Data Integrity
- HTML structure is preserved for document layout
- Text content is preserved
- Styling is sanitized but preserved where safe

## Usage

### In Python Code

```python
from html_sanitizer import sanitize_html, validate_html

# Sanitize HTML
clean_html = sanitize_html(raw_html)

# Validate HTML before sanitization
validation = validate_html(raw_html)
if not validation['is_valid']:
    print("HTML contains dangerous content:", validation['errors'])
```

### Configuration

Sanitization rules are defined in `backend/html_sanitizer_config.json`. To modify rules:

1. Edit the JSON configuration file
2. Restart the application
3. All new HTML will use updated rules

## Examples

### Allowed HTML
```html
<div class="header">
    <h1 style="color: blue;">Title</h1>
    <p>Content with <strong>bold</strong> text</p>
    <table border="1">
        <tr><th>Header</th></tr>
        <tr><td>Data</td></tr>
    </table>
</div>
```

### Forbidden HTML (will be sanitized)
```html
<script>alert('XSS')</script>  <!-- REMOVED -->
<div onclick="evil()">Click</div>  <!-- onclick removed -->
<a href="javascript:alert(1)">Link</a>  <!-- href removed -->
<iframe src="evil.com"></iframe>  <!-- REMOVED -->
```

## Testing

Run the sanitizer module directly to test:

```bash
python backend/html_sanitizer.py
```

This will demonstrate sanitization of test HTML containing both safe and dangerous content.
