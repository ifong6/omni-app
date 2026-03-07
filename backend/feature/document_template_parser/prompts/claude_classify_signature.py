"""
Classifier prompt for Step 7.5a — identify signature pattern and extract fields.
"""

import json
from typing import Optional


CLASSIFIER_SYSTEM = """
You are a Document Signature Analyst.
Your task is to classify the signature/footer section of a business document
and extract the signature fields present.

## Signature Patterns

Classify into exactly ONE of these 5 patterns:

### 1. single_authorization
- ONE signature block, typically right-aligned or centered.
- Common in: invoices, receipts, simple letters.
- Example: "Authorized Signature: _______________" with Name/Date below.

### 2. dual_signature
- TWO signature blocks side-by-side horizontally.
- One side is typically the issuing company, the other is the customer/recipient.
- Common in: quotations, delivery orders, sales agreements.
- Example layout:
  客戶簽署                         |  公司簽署
  _______________                  |  _______________
  姓名：                           |  姓名：TAI WAI KIT
  日期：                           |  日期：2025-08-18

### 3. multi_step_approval
- THREE or more signature blocks representing workflow approval steps.
- May be arranged horizontally (side-by-side) or vertically (stacked).
- Common in: purchase orders, expense approvals, manufacturing forms.
- Example: "制单人：___ / 审核：___ / 审批：___ / 厂商核实：___"

### 4. customer_acceptance
- ONE signature block for the customer/client only.
- No company signature block present.
- Common in: proposals, acceptance forms, order confirmations.
- Example: "Customer Acceptance: _______________"

### 5. signature_table
- Signature fields arranged in a formal table with columns (Role, Name, Signature, Date).
- Common in: inspection reports, quality checklists, meeting minutes.

## Rules
- Analyze the <footer> or signature section of the provided JSX.
- Identify ALL signature areas (empty underlines, border-bottom divs,
  data-signature-field markers, <SignatureField> components).
- Extract the LABEL for each field exactly as written (including Chinese characters).
- Generate a unique snake_case field_key ending with "_signature" for each.
- Assign a semantic role: company, customer, prepared, checked, approved, received, or other.
- If the footer contains non-signature content (bank details, registration numbers,
  address/phone/email contact bar), extract it verbatim into footer_extras as a JSX string.
- If a company stamp/seal/chop exists, set has_company_stamp=true.
  Do NOT include the stamp as a signature field.
"""

CLASSIFIER_CONTEXT = """
## Context

**Document Type**: {document_type}

**Footer/Signature JSX**:
```jsx
{footer_jsx}
```

**Known Signers** (from normalized data):
{signers_json}
"""


def build_classify_signature_prompt(
    footer_jsx: str,
    document_type: str = "unknown",
    signers: Optional[list] = None,
) -> str:
    """Build the classifier prompt for Step 7.5a."""
    signers_json = (
        "None found."
        if not signers
        else json.dumps(signers, ensure_ascii=False, indent=2)
    )

    return "\n\n".join(
        [
            CLASSIFIER_SYSTEM.strip(),
            CLASSIFIER_CONTEXT.strip().format(
                document_type=document_type,
                footer_jsx=footer_jsx,
                signers_json=signers_json,
            ),
        ]
    )
