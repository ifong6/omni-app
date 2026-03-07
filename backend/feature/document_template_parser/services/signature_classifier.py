"""
Step 7.5a — Classify the signature pattern from the templatized footer JSX.
"""

import re
from typing import Optional

try:
    from backend.util_services.llm_wrapper import invoke_llm
except ImportError:
    from util_services.llm_wrapper import invoke_llm

from ..prompts.claude_classify_signature import build_classify_signature_prompt
from ..graph.models import SignatureClassification
from ..config.settings import settings


def _extract_footer_jsx(template_jsx: str) -> str:
    """
    Extract the <footer>...</footer> section from the full template JSX.
    Falls back to signature markers or last portion if no <footer> tag found.
    """
    match = re.search(
        r"<footer\b[^>]*>.*?</footer>",
        template_jsx,
        flags=re.DOTALL,
    )
    if match:
        return match.group(0)

    sig_markers = [
        "signature", "Signature", "簽署", "簽名",
        "Prepared By", "Approved By", "Authorized",
        "data-signature-field", "SignatureField",
        "审核", "审批", "制单人", "厂商核实",
    ]
    lines = template_jsx.split("\n")
    for i, line in enumerate(lines):
        if any(marker in line for marker in sig_markers):
            return "\n".join(lines[max(0, i - 5):])

    return template_jsx[-2000:]


def classify_signature(
    template_jsx: str,
    document_type: str = "unknown",
    signers: Optional[list] = None,
) -> SignatureClassification:
    """
    Run the signature classifier LLM call.

    Args:
        template_jsx: Full template JSX from step 7.
        document_type: Document type string (quotation, invoice, etc.).
        signers: List of NormalizedSigner dicts from normalized_data.

    Returns:
        SignatureClassification with pattern, fields, and metadata.
    """
    footer_jsx = _extract_footer_jsx(template_jsx)

    prompt = build_classify_signature_prompt(
        footer_jsx=footer_jsx,
        document_type=document_type,
        signers=signers,
    )

    result: SignatureClassification = invoke_llm(
        prompt=prompt,
        response_model=SignatureClassification,
        llm_model=settings.CLAUDE_MODEL,
    )

    print(
        f"[CLASSIFY_SIG] Pattern: {result.pattern.value} | "
        f"Fields: {[f.field_key for f in result.fields]} | "
        f"Stamp: {result.has_company_stamp}"
    )

    return result
