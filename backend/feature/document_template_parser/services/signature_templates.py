"""
Step 7.5b — Pre-built signature section templates.
Maps SignatureClassification -> clean <footer> JSX using CSS Grid.
"""

from typing import List

from ..graph.models import (
    SignatureClassification,
    SignatureFieldInfo,
    SignaturePattern,
)


def _sig_block(field: SignatureFieldInfo) -> str:
    """Build a single signature block with SignatureField + optional name/date lines."""
    lines = [
        f'<SignatureField fieldKey="{field.field_key}" label="" '
        f"props={{props}} setProps={{setProps}} />",
    ]
    if field.has_name_line:
        lines.append(
            "<div className=\"flex\" style={{marginTop: '8px'}}>"
            "<span className=\"w-12\" style={{fontSize: '13px'}}>"
            f"姓名：</span><span></span></div>"
        )
    if field.has_date_line:
        lines.append(
            "<div className=\"flex\" style={{marginTop: '4px'}}>"
            "<span className=\"w-12\" style={{fontSize: '13px'}}>"
            f"日期：</span><span></span></div>"
        )
    return "\n              ".join(lines)


def _label_row(field: SignatureFieldInfo) -> str:
    """Build a label <p> for one grid cell."""
    if field.label:
        return (
            f"<p style={{{{fontSize: '13px', marginBottom: 0}}}}>"
            f"{field.label}</p>"
        )
    return "<p style={{marginBottom: 0}}>&nbsp;</p>"


# ---------------------------------------------------------------------------
# Pattern 1: Single Authorization — one sig block, right-aligned
# ---------------------------------------------------------------------------

def _build_single_authorization(fields: List[SignatureFieldInfo]) -> str:
    field = fields[0] if fields else SignatureFieldInfo(
        field_key="authorized_signature",
        label="Authorized Signature",
        role="company",
        has_name_line=True,
        has_date_line=True,
    )
    return f"""      {{/* Signature Section — Single Authorization */}}
      <footer style={{{{display: 'grid', gridTemplateColumns: '1fr 1fr', columnGap: '48px', rowGap: '8px', marginTop: '48px'}}}}>
        <div></div>
        {_label_row(field)}

        <div></div>
        <div>
          {_sig_block(field)}
        </div>
      </footer>"""


# ---------------------------------------------------------------------------
# Pattern 2: Dual Signature — two blocks side-by-side
# ---------------------------------------------------------------------------

def _build_dual_signature(fields: List[SignatureFieldInfo]) -> str:
    while len(fields) < 2:
        fields.append(SignatureFieldInfo(
            field_key=f"signature_{len(fields) + 1}",
            label=f"Signature {len(fields) + 1}",
            role="other",
            has_name_line=True,
            has_date_line=True,
        ))
    left, right = fields[0], fields[1]

    return f"""      {{/* Signature Section — Dual Signature */}}
      <footer style={{{{display: 'grid', gridTemplateColumns: '1fr 1fr', columnGap: '48px', rowGap: '8px', marginTop: '48px'}}}}>
        {_label_row(left)}
        {_label_row(right)}

        <div>
          {_sig_block(left)}
        </div>
        <div>
          {_sig_block(right)}
        </div>
      </footer>"""


# ---------------------------------------------------------------------------
# Pattern 3: Multi-Step Approval — N blocks in equal-width grid
# ---------------------------------------------------------------------------

def _build_multi_step_approval(fields: List[SignatureFieldInfo]) -> str:
    if not fields:
        fields = [
            SignatureFieldInfo(
                field_key="prepared_by_signature", label="Prepared By",
                role="prepared", has_name_line=True, has_date_line=True,
            ),
            SignatureFieldInfo(
                field_key="checked_by_signature", label="Checked By",
                role="checked", has_name_line=True, has_date_line=True,
            ),
            SignatureFieldInfo(
                field_key="approved_by_signature", label="Approved By",
                role="approved", has_name_line=True, has_date_line=True,
            ),
        ]

    n = len(fields)
    grid_cols = " ".join(["1fr"] * n)

    label_cells = "\n        ".join(_label_row(f) for f in fields)
    sig_cells = "\n        ".join(
        f"<div>\n          {_sig_block(f)}\n        </div>" for f in fields
    )

    return f"""      {{/* Signature Section — Multi-Step Approval */}}
      <footer style={{{{display: 'grid', gridTemplateColumns: '{grid_cols}', columnGap: '32px', rowGap: '8px', marginTop: '48px'}}}}>
        {label_cells}

        {sig_cells}
      </footer>"""


# ---------------------------------------------------------------------------
# Pattern 4: Customer Acceptance — single customer block, left-aligned
# ---------------------------------------------------------------------------

def _build_customer_acceptance(fields: List[SignatureFieldInfo]) -> str:
    field = fields[0] if fields else SignatureFieldInfo(
        field_key="customer_signature",
        label="Customer Acceptance",
        role="customer",
        has_name_line=True,
        has_date_line=True,
    )
    return f"""      {{/* Signature Section — Customer Acceptance */}}
      <footer style={{{{marginTop: '48px'}}}}>
        <div style={{{{maxWidth: '350px'}}}}>
          {_label_row(field)}
          <div style={{{{marginTop: '8px'}}}}>
            {_sig_block(field)}
          </div>
        </div>
      </footer>"""


# ---------------------------------------------------------------------------
# Pattern 5: Signature Table — table with Role / Signature / Date columns
# ---------------------------------------------------------------------------

def _build_signature_table(fields: List[SignatureFieldInfo]) -> str:
    if not fields:
        fields = [
            SignatureFieldInfo(
                field_key="inspector_signature", label="Inspector",
                role="other", has_name_line=False, has_date_line=True,
            ),
        ]

    rows = []
    for f in fields:
        rows.append(
            f'<tr>\n'
            f'                <td className="border border-black px-3 py-2 text-sm">{f.label}</td>\n'
            f'                <td className="border border-black px-3 py-2">\n'
            f'                  <SignatureField fieldKey="{f.field_key}" label="" props={{props}} setProps={{setProps}} />\n'
            f'                </td>\n'
            f'                <td className="border border-black px-3 py-2 text-sm text-center">'
            f'<span style={{{{borderBottom: "1px solid #ccc", display: "inline-block", minWidth: "80px"}}}}>&nbsp;</span></td>\n'
            f'              </tr>'
        )
    rows_jsx = "\n              ".join(rows)

    return f"""      {{/* Signature Section — Signature Table */}}
      <footer style={{{{marginTop: '48px'}}}}>
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th className="border border-black px-3 py-2 text-left text-sm" style={{{{width: '25%'}}}}>Role</th>
              <th className="border border-black px-3 py-2 text-center text-sm" style={{{{width: '50%'}}}}>Signature</th>
              <th className="border border-black px-3 py-2 text-center text-sm" style={{{{width: '25%'}}}}>Date</th>
            </tr>
          </thead>
          <tbody>
              {rows_jsx}
          </tbody>
        </table>
      </footer>"""


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

_TEMPLATE_BUILDERS = {
    SignaturePattern.SINGLE_AUTHORIZATION: _build_single_authorization,
    SignaturePattern.DUAL_SIGNATURE: _build_dual_signature,
    SignaturePattern.MULTI_STEP_APPROVAL: _build_multi_step_approval,
    SignaturePattern.CUSTOMER_ACCEPTANCE: _build_customer_acceptance,
    SignaturePattern.SIGNATURE_TABLE: _build_signature_table,
}


def build_signature_footer(classification: SignatureClassification) -> str:
    """
    Map a SignatureClassification to a clean, pre-built <footer> JSX string.
    Entirely deterministic — no LLM involved.
    """
    builder = _TEMPLATE_BUILDERS[classification.pattern]
    footer_jsx = builder(list(classification.fields))

    # Append non-signature footer content (bank details, contact info) if present
    if classification.footer_extras:
        # Insert extras at the end of the footer, before closing tag
        footer_jsx = footer_jsx.rstrip()
        if footer_jsx.endswith("</footer>"):
            footer_jsx = (
                footer_jsx[: -len("</footer>")]
                + f"\n        <div className=\"mt-6\">{classification.footer_extras}</div>\n"
                + "      </footer>"
            )

    return footer_jsx
