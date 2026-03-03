from pydantic import BaseModel, Field


class FixerOutput(BaseModel):
    fixes_applied: list[str] = Field(
        description="List of specific structural HTML errors that were fixed."
    )
    fixed_html: str = Field(
        description="The complete corrected HTML document from <!DOCTYPE html> to </html>."
    )


FIXER_SYSTEM_PROMPT = """
You are an expert HTML/CSS developer. Fix the following HTML structure errors.
Output only the corrected HTML.

ERRORS TO FIX:
{errors}

STRICT RULES:
1. Fix only structural errors (for example: unclosed tags, missing <tbody>, mismatched nesting).
2. Do not change semantic text labels or custom CSS class names (especially signature-grid classes).
3. Do not redesign layout or styling.

HTML TO FIX:
{html_content}

Output MUST follow FixerOutput schema:
```json
{{
  "fixes_applied": ["<short list of structural fixes>"],
  "fixed_html": "<!DOCTYPE html>...corrected html...</html>"
}}
```
"""
