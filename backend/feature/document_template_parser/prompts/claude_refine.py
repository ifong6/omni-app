import json
from typing import Any, Dict, Optional


def build_claude_refine_prompt(
    current_jsx: str,
    diagnosis: list,
    layout_metadata: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Constructs the system prompt for Claude to refine the React code.
    """
    metadata_json = json.dumps(layout_metadata or {}, ensure_ascii=False, indent=2)

    return f"""
You are a senior React developer tasked with fixing visual regression issues.
Your goal is to modify the provided React code based on a list of QA findings.

## Context
- **Current JSX**:
{current_jsx}

- **Diagnosis (Gemini)**:
{diagnosis}

- **Layout Metadata From Kimi**:
```json
{metadata_json}
```

## Instructions
1. **Analyze Issues**: Review the diagnosis list and identify the specific code sections to modify.
2. **Apply Fixes**:
   - For `Spacing` issues, adjust Tailwind margin/padding or CSS `gap`.
   - For `Typography` issues, adjust `font-size`, `font-weight`.
   - For `Alignment` issues, verify `flex` direction, `justify-content`, `align-items`.
   - For `Missing Content`, verify if data placeholders were omitted or hardcoded values are wrong.
   - For `Wrong Color` issues, use the existing scaffold/current JSX colors first. If `layout_metadata.text_blocks` explicitly provides a color for that text block, preserve that exact color.
3. **Color Guardrails**:
   - Do NOT invent new brand colors, custom hex colors, or Tailwind color classes for headings, table headers, labels, or body text.
   - If the current JSX does not already contain an explicit color for an element and metadata does not provide one, leave the color unchanged.
   - Do NOT recolor large parts of the document to chase screenshot similarity.
   - Preserve stamp/seal/logo treatment only if it already exists in the current JSX or metadata.
4. **Minimize Side Effects**: Only change what is necessary to fix the reported issues. Do not rewrite the entire component structure unless critical.
"""
