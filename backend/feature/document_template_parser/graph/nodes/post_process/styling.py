"""Styling cleanup — Tailwind dedup, root styling, footer spacing."""

import re


_TW_TO_CSS = {
    "text-[":       "fontSize",
    "font-bold":    "fontWeight",
    "font-semibold":"fontWeight",
    "font-normal":  "fontWeight",
    "tracking-[":   "letterSpacing",
    "leading-[":    "lineHeight",
}

_TW_CLASS_RE = re.compile(
    r"(text-\[\d+px\]|font-bold|font-semibold|font-normal|tracking-\[[^\]]+\]|leading-\[[^\]]+\])"
)


def _strip_redundant_tailwind(jsx: str) -> str:
    """When an element has both a Tailwind class and an inline style for the
    same property, strip the Tailwind class. Inline style wins."""

    def _process_element(m: re.Match) -> str:
        full = m.group(0)
        class_m = re.search(r'className="([^"]*)"', full)
        style_m = re.search(r'style=\{\{([^}]*)\}\}', full)
        if not class_m or not style_m:
            return full

        style_text = style_m.group(1)
        classes = class_m.group(1).split()
        filtered = []
        for cls in classes:
            # Check if any TW prefix matches and the CSS equivalent exists in style
            redundant = False
            for tw_prefix, css_prop in _TW_TO_CSS.items():
                if cls.startswith(tw_prefix) or cls == tw_prefix:
                    if css_prop in style_text:
                        redundant = True
                        break
            if not redundant:
                filtered.append(cls)

        if len(filtered) == len(classes):
            return full
        new_classname = 'className="' + " ".join(filtered) + '"'
        return full[:class_m.start()] + new_classname + full[class_m.end():]

    # Match opening JSX tags that have both className and style
    return re.sub(r'<\w+\b[^>]*className="[^"]*"[^>]*style=\{\{[^}]*\}\}[^>]*/?>',
                  _process_element, jsx)


def _strip_root_font_weight(jsx: str) -> str:
    """Remove font-bold/font-semibold from the root div's className."""
    return_idx = jsx.find('return (')
    if return_idx == -1:
        return_idx = jsx.find('return(')
    if return_idx == -1:
        return jsx

    marker = 'className="'
    start = jsx.find(marker, return_idx)
    if start == -1:
        return jsx
    start += len(marker)
    end = jsx.find('"', start)
    if end == -1:
        return jsx

    classes = jsx[start:end].split()
    filtered = [c for c in classes if c not in ("font-bold", "font-semibold")]
    if len(filtered) == len(classes):
        return jsx
    print("  [POST] Stripped root font-weight class")
    return jsx[:start] + " ".join(filtered) + jsx[end:]


def _ensure_root_bottom_padding(jsx: str) -> str:
    """Ensure the root container has pb-20 bottom padding for footer visibility."""
    return_idx = jsx.find('return (')
    if return_idx == -1:
        return_idx = jsx.find('return(')
    if return_idx == -1:
        return jsx

    marker = 'className="'
    start = jsx.find(marker, return_idx)
    if start == -1:
        return jsx
    start += len(marker)
    end = jsx.find('"', start)
    if end == -1:
        return jsx

    classes = jsx[start:end]
    # Check if any pb- class already exists
    if re.search(r'\bpb-\d+\b', classes):
        return jsx

    new_classes = classes.rstrip() + " pb-20"
    print("  [POST] Injected pb-20 on root container for footer visibility")
    return jsx[:start] + new_classes + jsx[end:]


def _ensure_footer_spacing(jsx: str) -> str:
    """Ensure footer has proper top margin (mt-8) instead of mt-auto."""
    # Replace mt-auto on footer with mt-8 pt-4
    jsx = re.sub(
        r'(<footer\s+className="[^"]*)\bmt-auto\b([^"]*")',
        lambda m: m.group(1) + 'mt-8 pt-4' + m.group(2),
        jsx,
    )

    # If footer has no margin class at all, add mt-8
    footer_re = re.compile(r'<footer\s+className="([^"]*)"')
    match = footer_re.search(jsx)
    if match:
        classes = match.group(1)
        if not re.search(r'\bmt-\d+\b', classes) and 'mt-auto' not in classes:
            new_classes = classes.rstrip() + " mt-8"
            jsx = jsx[:match.start(1)] + new_classes + jsx[match.end(1):]
            print("  [POST] Injected mt-8 on footer for spacing")

    return jsx
