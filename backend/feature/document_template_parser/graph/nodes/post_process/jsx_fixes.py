"""JSX pattern fixes — mutation fixes, setProps, ternary stripping."""

import re


# ---------------------------------------------------------------------------
# Item mutation fixer — rewrite direct property assignment to spread syntax
# ---------------------------------------------------------------------------

_MUTATION_BUG_RE = re.compile(
    r"(new\w*Items)\[(\w+)\]\.(\w+)\s*=\s*([^;]+);",
)


def _fix_item_mutation_pattern(jsx: str) -> str:
    """Fix direct mutation: newItems[i].field = val → newItems[i] = {...newItems[i], field: val}"""
    def _repl(m: re.Match) -> str:
        arr, idx, field, val = m.group(1), m.group(2), m.group(3), m.group(4).strip()
        return f"{arr}[{idx}] = {{ ...{arr}[{idx}], {field}: {val} }};"

    result = _MUTATION_BUG_RE.sub(_repl, jsx)
    if result != jsx:
        count = len(_MUTATION_BUG_RE.findall(jsx))
        print(f"  [POST] Fixed {count} direct mutation pattern(s)")
    return result


# ---------------------------------------------------------------------------
# setProps functional updater fixer — convert object form to functional form
# ---------------------------------------------------------------------------

def _fix_setprops_object_form(jsx: str) -> str:
    """Convert setProps({ ...props, X }) → setProps(prev => ({ ...prev, X }))

    Uses brace-depth tracking to find the matching closing `})` and rewrite
    with correct parenthesisation: `setProps(prev => ({ ...prev, X }))`.
    """
    result = jsx
    search_start = 0
    count = 0

    while True:
        # Find next occurrence of the pattern
        idx = result.find("setProps({ ...props,", search_start)
        if idx == -1:
            idx = result.find("setProps({...props,", search_start)
        if idx == -1:
            break

        # Find the opening brace of the object literal
        brace_start = result.index("{", idx + len("setProps("))
        depth = 0
        i = brace_start
        while i < len(result):
            if result[i] == "{":
                depth += 1
            elif result[i] == "}":
                depth -= 1
                if depth == 0:
                    # i points to the closing }, result[i+1] should be ")"
                    inner = result[brace_start + 1 : i]  # object contents
                    inner = inner.replace("...props,", "...prev,", 1)
                    inner = inner.replace("...props ", "...prev ", 1)
                    replacement = f"setProps(prev => ({{{inner}}}))"
                    # +2 to skip the original `})`
                    result = result[:idx] + replacement + result[i + 2 :]
                    count += 1
                    search_start = idx + len(replacement)
                    break
            i += 1
        else:
            break  # unterminated — stop to avoid infinite loop

    if count:
        print(f"  [POST] Converted {count} setProps({{...props}}) to functional form")
    return result


# ---------------------------------------------------------------------------
# Ghost input ternary stripper — replace interactive ternaries with always-on
# ---------------------------------------------------------------------------

_DATA_FIELD_TERNARY_RE = re.compile(
    r"\{props\.interactive\s*\?\s*\(\s*<input\b[^>]*"
    r"value=\{props\.(\w+)\}"
    r"[^>]*/>\s*\)\s*:\s*\(\s*<span[^>]*>\{props\.\1\}</span>\s*\)\s*\}",
    flags=re.DOTALL,
)

# Data field keys that should NOT be converted (they need interactive gating)
_EXEMPT_FIELDS = {"items", "signature_map", "logo_map", "interactive"}


def _strip_data_field_ternaries(jsx: str) -> str:
    """Replace props.interactive ternary for data fields with always-on ghost inputs."""
    def _repl(m: re.Match) -> str:
        field = m.group(1)
        if field in _EXEMPT_FIELDS:
            return m.group(0)
        return (
            f'<input value={{props.{field}}} '
            f'onChange={{(e) => setProps(prev => ({{ ...prev, {field}: e.target.value }}))}} '
            f'className="bg-transparent border-none outline-none w-full '
            f'focus:border-b focus:border-blue-300 focus:bg-blue-50/30" '
            f'style={{{{ font: "inherit", color: "inherit", padding: 0 }}}} />'
        )

    result = _DATA_FIELD_TERNARY_RE.sub(_repl, jsx)
    if result != jsx:
        print("  [POST] Converted data-field ternaries to ghost inputs")
    return result
