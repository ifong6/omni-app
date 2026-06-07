"""Textarea auto-sizing based on default content line count."""

import re
from typing import Any, Dict, Optional


def _auto_size_textareas(jsx: str, props_schema: Optional[Dict[str, Any]] = None) -> str:
    """Auto-size textarea min-height based on the number of lines in default content.

    LLM often generates ``min-h-[60px]`` (~3 lines) which clips longer content
    like remarks or terms.  Compute a better height from the schema default
    value's line count: ``line_count * 20px + 16px`` (padding).
    """
    properties = (props_schema or {}).get("properties", {})
    if not properties:
        return jsx

    # Match <textarea ... value={props.FIELD} ... min-h-[NNpx] ...>
    textarea_re = re.compile(
        r"(<textarea\b[^>]*?)"                     # group 1: everything before closing >
        r"(>|/>)",                                  # group 2: closing
        flags=re.DOTALL,
    )

    def _resize(m: re.Match) -> str:
        tag = m.group(1)

        # Extract the prop key from value={props.X || ''} or value={props.X}
        prop_match = re.search(r"value=\{props\.(\w+)", tag)
        if not prop_match:
            print(f"    [AUTOSIZE] textarea found but no value={{props.X}} match")
            return m.group(0)

        prop_key = prop_match.group(1)
        prop = properties.get(prop_key)
        if not isinstance(prop, dict):
            print(f"    [AUTOSIZE] {prop_key}: not in schema, skipping")
            return m.group(0)

        default_val = prop.get("default", "")
        if not isinstance(default_val, str) or not default_val.strip():
            print(f"    [AUTOSIZE] {prop_key}: empty/non-string default, skipping")
            return m.group(0)

        line_count = default_val.count("\n") + 1
        if line_count <= 3:
            print(f"    [AUTOSIZE] {prop_key}: {line_count} lines (<=3), keeping default")
            return m.group(0)  # 60px is fine for ≤3 lines

        target_h = line_count * 24 + 16  # 24px per line + 16px padding

        # Replace existing min-h-[NNpx] or inject one
        minh_re = re.compile(r"min-h-\[\d+px\]")
        if minh_re.search(tag):
            new_tag = minh_re.sub(f"min-h-[{target_h}px]", tag)
        else:
            # Inject into className if present
            cn_match = re.search(r'className="([^"]*)"', tag)
            if cn_match:
                new_classes = cn_match.group(1).rstrip() + f" min-h-[{target_h}px]"
                new_tag = tag[:cn_match.start(1)] + new_classes + tag[cn_match.end(1):]
            else:
                return m.group(0)

        print(f"  [POST] Auto-sized textarea for {prop_key}: {line_count} lines -> min-h-[{target_h}px]")
        return new_tag + m.group(2)

    textarea_count = len(textarea_re.findall(jsx))
    print(f"    [AUTOSIZE] Found {textarea_count} <textarea> tags in JSX")
    return textarea_re.sub(_resize, jsx)
