"""Color sanitization — strip hallucinated text colors not backed by metadata."""

import re
from typing import Any, Dict, Optional, Set


_NEUTRAL_COLOR_FAMILIES = {"gray", "slate", "zinc", "neutral", "stone", "black", "white"}

# Matches Tailwind text-color classes like text-red-900, but NOT hover:text-red-600
_TW_TEXT_COLOR_RE = re.compile(
    r"(?<!:)\btext-(red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue"
    r"|indigo|violet|purple|fuchsia|pink|rose)-\d{2,3}\b"
)

# Matches inline JSX color property: color: '#8B0000' or color: 'rgb(139,0,0)' etc.
_INLINE_COLOR_RE = re.compile(
    r"""color:\s*['"](?P<val>[^'"]+)['"]\s*,?\s*"""
)

_NEAR_BLACK_HEX = {"#000", "#000000", "#111", "#111111", "#222", "#222222", "#333", "#333333"}


def _extract_allowed_colors(layout_metadata: Optional[Dict[str, Any]]) -> Set[str]:
    """Collect explicit color values from layout metadata text_blocks."""
    allowed: Set[str] = set()
    if not layout_metadata:
        return allowed
    for block in layout_metadata.get("text_blocks", []):
        color = (block.get("style") or {}).get("color")
        if color:
            allowed.add(color.lower())
    return allowed


def _is_allowed_color_value(val: str, allowed: Set[str]) -> bool:
    """Check if an inline color value is allowed (metadata-backed or near-black)."""
    v = val.strip().lower()
    if v in allowed:
        return True
    if v in _NEAR_BLACK_HEX:
        return True
    if v in ("black", "white", "inherit", "currentcolor", "transparent"):
        return True
    # rgb(0-50, 0-50, 0-50) → near-black
    m = re.match(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", v)
    if m and all(int(c) < 51 for c in m.groups()):
        return True
    return False


def _sanitize_colors(jsx: str, layout_metadata: Optional[Dict[str, Any]]) -> str:
    """Remove hallucinated text colors not present in layout metadata."""
    allowed = _extract_allowed_colors(layout_metadata)

    # 1) Strip non-neutral Tailwind text-color classes from className attributes.
    #    Preserve colors that are paired with hover:/focus: variants (interactive UI).
    def _classname_repl(m: re.Match) -> str:
        classes = m.group(1).split()
        if allowed:
            return m.group(0)  # metadata has explicit colors; keep as-is

        # Collect color families used in hover/focus pseudo-classes
        ui_families: Set[str] = set()
        for cls in classes:
            if ":" in cls:
                unprefixed = cls.split(":", 1)[1]
                tw_m = _TW_TEXT_COLOR_RE.match(unprefixed)
                if tw_m:
                    ui_families.add(tw_m.group(1))

        filtered = []
        for cls in classes:
            tw_m = _TW_TEXT_COLOR_RE.match(cls)
            if tw_m and tw_m.group(1) not in _NEUTRAL_COLOR_FAMILIES:
                if tw_m.group(1) in ui_families:
                    filtered.append(cls)  # keep — paired with hover/focus variant
                # else: strip hallucinated color
            else:
                filtered.append(cls)
        return 'className="' + " ".join(filtered) + '"'

    jsx = re.sub(r'className="([^"]*)"', _classname_repl, jsx)

    # 2) Strip non-allowed inline color styles from JSX style objects
    def _inline_repl(m: re.Match) -> str:
        val = m.group("val")
        if _is_allowed_color_value(val, allowed):
            return m.group(0)
        return ""

    jsx = _INLINE_COLOR_RE.sub(_inline_repl, jsx)

    return jsx
