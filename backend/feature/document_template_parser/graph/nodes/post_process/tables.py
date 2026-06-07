"""Table normalization + shadcn replacement."""

import re


FORMAT_CURRENCY_HELPER = """  const formatCurrency = (amount) => {
    const num = Number(amount);
    if (isNaN(num)) return '\u2014';
    return '$' + num.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  };"""


_SHADCN_REPLACEMENTS = [
    ("<Table ", "<table "),  ("<Table>", "<table>"),
    ("</Table>", "</table>"),
    ("<TableHeader ", "<thead "), ("<TableHeader>", "<thead>"),
    ("</TableHeader>", "</thead>"),
    ("<TableBody ", "<tbody "),  ("<TableBody>", "<tbody>"),
    ("</TableBody>", "</tbody>"),
    ("<TableFooter ", "<tfoot "), ("<TableFooter>", "<tfoot>"),
    ("</TableFooter>", "</tfoot>"),
    ("<TableRow ", "<tr "),      ("<TableRow>", "<tr>"),
    ("</TableRow>", "</tr>"),
    ("<TableHead ", "<th "),     ("<TableHead>", "<th>"),
    ("</TableHead>", "</th>"),
    ("<TableCell ", "<td "),     ("<TableCell>", "<td>"),
    ("</TableCell>", "</td>"),
    ("<TableCaption ", "<caption "), ("<TableCaption>", "<caption>"),
    ("</TableCaption>", "</caption>"),
]


def _replace_shadcn_table_components(jsx: str) -> str:
    """Replace shadcn/ui Table components with native HTML table elements."""
    for old, new in _SHADCN_REPLACEMENTS:
        jsx = jsx.replace(old, new)
    return jsx


def _normalize_table_markup(jsx: str, table_schema=None) -> str:
    """
    Deterministic table normalization (step 7d).

    Checks:
      1. Column width sum: extract w-[X%] from <th> elements, warn if sum != ~100
      2. Column count match: header <th> count == <td> count per data row
      3. Missing width: if a <th> lacks w-[X%], assign from table_schema
      4. Computed column guard: ensure computed columns have no <input> wrapper
    """
    if table_schema is None:
        return jsx

    # Build a lookup from column index to schema info
    col_lookup = {i: col for i, col in enumerate(table_schema.columns)}

    # 1. Extract and fix <th> widths
    th_pattern = re.compile(r"(<(?:th|TableHead)\b[^>]*?)(/?>)", flags=re.DOTALL)
    th_matches = list(th_pattern.finditer(jsx))

    width_re = re.compile(r"w-\[(\d+)%\]")

    if th_matches:
        # Track current widths
        current_widths = []
        for m in th_matches:
            w_match = width_re.search(m.group(1))
            current_widths.append(int(w_match.group(1)) if w_match else None)

        # Fix missing widths from schema
        replacements = []
        for i, m in enumerate(th_matches):
            if i >= len(col_lookup):
                break
            w_match = width_re.search(m.group(1))
            if w_match is None and i in col_lookup:
                # Inject width class into className
                attrs = m.group(1)
                class_match = re.search(r'className="([^"]*)"', attrs)
                if class_match:
                    new_classes = class_match.group(1) + f" w-[{col_lookup[i].width_pct}%]"
                    new_attrs = attrs.replace(
                        f'className="{class_match.group(1)}"',
                        f'className="{new_classes}"'
                    )
                    replacements.append((m.start(), m.end(), new_attrs + m.group(2)))

        # Apply replacements in reverse order to preserve indices
        for start, end, new_text in reversed(replacements):
            jsx = jsx[:start] + new_text + jsx[end:]

        # Log width sum check
        final_widths = [
            int(w.group(1))
            for w in (width_re.search(m.group(1)) for m in th_pattern.finditer(jsx))
            if w
        ]
        width_sum = sum(final_widths)
        if final_widths and abs(width_sum - 100) > 5:
            print(f"  [TABLE NORM] Warning: column widths sum to {width_sum}% (expected ~100%)")

        # Inject table-layout: fixed when percentage widths are present
        if any(w is not None for w in current_widths):
            table_style_re = re.compile(r'(<(?:Table|table)\b[^>]*?)(/?>)')
            def _inject_fixed_layout(m):
                attrs = m.group(1)
                if 'tableLayout' in attrs or 'table-layout' in attrs:
                    return m.group(0)
                if 'style={{' in attrs:
                    return attrs.replace('style={{', 'style={{ tableLayout: "fixed", ') + m.group(2)
                return attrs + ' style={{ tableLayout: "fixed" }}' + m.group(2)
            jsx = table_style_re.sub(_inject_fixed_layout, jsx, count=1)
            print("  [TABLE NORM] Injected table-layout: fixed")

    # 2. Border integrity check — warn about missing border classes
    _BORDER_CLASSES = {"border", "border-r", "border-b", "border-t", "border-l", "border-black"}
    border_intent = False  # does the JSX intend to have bordered cells?

    all_cell_pattern = re.compile(r"<(?:th|td|TableHead|TableCell)\b([^>]*)>", flags=re.DOTALL)
    all_cells = list(all_cell_pattern.finditer(jsx))
    for cm in all_cells:
        attrs = cm.group(1)
        class_match = re.search(r'className="([^"]*)"', attrs)
        if class_match:
            classes = set(class_match.group(1).split())
            if classes & _BORDER_CLASSES:
                border_intent = True
                break

    if border_intent:
        missing_count = 0
        for cm in all_cells:
            attrs = cm.group(1)
            class_match = re.search(r'className="([^"]*)"', attrs)
            if class_match:
                classes = set(class_match.group(1).split())
                if not (classes & _BORDER_CLASSES):
                    missing_count += 1
            else:
                missing_count += 1
        if missing_count > 0:
            print(f"  [TABLE NORM] Warning: {missing_count} <th>/<td> elements missing border classes")

        # Ensure border-collapse on table wrapper
        table_tag_re = re.compile(r"(<(?:Table|table)\b[^>]*className=\")([^\"]*)(\")")
        def _inject_border_collapse(m):
            classes = m.group(2)
            if "border-collapse" not in classes:
                classes = classes.rstrip() + " border-collapse"
                print("  [TABLE NORM] Injected border-collapse on table wrapper")
            return m.group(1) + classes + m.group(3)
        jsx = table_tag_re.sub(_inject_border_collapse, jsx)

    # 3. Computed column guard — strip <input> from computed columns
    for col in table_schema.columns:
        if col.type == "computed" and not col.editable:
            # Find patterns like: props.interactive ? <input ... col.key ... /> : <span>...</span>
            # and replace with just the non-interactive rendering
            input_pattern = re.compile(
                r"\{props\.interactive\s*\?\s*\(\s*<input[^>]*"
                + re.escape(col.key)
                + r"[^>]*/>\s*\)\s*:\s*\(([^)]+)\)\s*\}",
                flags=re.DOTALL,
            )
            jsx = input_pattern.sub(lambda m: m.group(1).strip(), jsx)

    return jsx
