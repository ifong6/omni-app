"""
Step 7.5 — Signature section normalizer.
Orchestrates: classify (LLM for metadata) -> validate & patch (deterministic).
The LLM templatize step should already produce correct <SignatureField> components
inside the original footer layout. This step only validates and patches missing attrs.
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..graph.models import SignatureClassification
from .signature_classifier import classify_signature


def _validate_and_patch_footer(
    template_jsx: str,
    classification: SignatureClassification,
) -> str:
    """
    Validate that the LLM-generated footer has the expected <SignatureField>
    components and patch missing props/setProps attributes. Does NOT replace
    the footer layout — only ensures each field is functional.
    """
    expected_keys = [f.field_key for f in classification.fields]

    # Check each expected SignatureField exists
    for key in expected_keys:
        pattern = re.compile(rf'<SignatureField\b[^>]*fieldKey="{re.escape(key)}"')
        if not pattern.search(template_jsx):
            print(f"  [SIG_VALIDATE] Warning: missing <SignatureField fieldKey=\"{key}\"> in footer")

    # Patch: ensure every <SignatureField> has props={props} and setProps={setProps}
    def _patch_sig_field(m: re.Match) -> str:
        attrs = m.group("attrs")
        if "props={props}" not in attrs:
            attrs = f"{attrs} props={{props}}"
        if "setProps={setProps}" not in attrs:
            attrs = f"{attrs} setProps={{setProps}}"
        if "label=" not in attrs:
            attrs = f'{attrs} label=""'
        return f"<SignatureField{attrs} />"

    sig_re = re.compile(r"<SignatureField\b(?P<attrs>[^>]*?)/>", flags=re.DOTALL)
    template_jsx = sig_re.sub(_patch_sig_field, template_jsx)

    found_keys = re.findall(r'<SignatureField\b[^>]*fieldKey="([^"]+)"', template_jsx)
    print(f"  [SIG_VALIDATE] Expected: {expected_keys} | Found: {found_keys}")

    return template_jsx


def run_signature_normalize(
    template_jsx: str,
    props_schema: Dict[str, Any],
    document_type: str = "unknown",
    signers: Optional[list] = None,
    output_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Step 7.5: Classify signature pattern (for metadata/logging),
    then validate & patch existing <SignatureField> components in the JSX.

    Args:
        template_jsx: Post-processed template JSX from step 7.
        props_schema: Props schema from step 7.
        document_type: Document type string from normalized_data.
        signers: List of signer dicts from normalized_data["signatures"].
        output_dir: Optional directory to persist artifacts.

    Returns:
        dict with keys: template_jsx, props_schema, classification
    """
    # Step 7.5a: Classify (for metadata/logging)
    classification = classify_signature(
        template_jsx=template_jsx,
        document_type=document_type,
        signers=signers,
    )

    # Step 7.5b: Validate & patch (do NOT replace footer layout)
    updated_jsx = _validate_and_patch_footer(template_jsx, classification)

    # Persist artifacts if output_dir provided
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "signature_classification.json").write_text(
            json.dumps(classification.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(
            f"[SIG_NORMALIZE] Pattern: {classification.pattern.value} | "
            f"Saved to {output_dir.name}/"
        )

    return {
        "template_jsx": updated_jsx,
        "props_schema": props_schema,
        "classification": classification.model_dump(),
    }
