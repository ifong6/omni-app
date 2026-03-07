"""
Step 7.5 — Signature section normalizer.
Orchestrates: classify (LLM) -> map (deterministic) -> splice into template.
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, Optional

from ..graph.models import SignatureClassification
from .signature_classifier import classify_signature
from .signature_templates import build_signature_footer


def _replace_footer_in_jsx(template_jsx: str, new_footer: str) -> str:
    """
    Replace the existing <footer>...</footer> in the template JSX
    with the new pre-built footer.
    """
    pattern = re.compile(
        r"<footer\b[^>]*>.*?</footer>",
        flags=re.DOTALL,
    )
    if pattern.search(template_jsx):
        return pattern.sub(new_footer, template_jsx, count=1)

    # Fallback: insert before the last two </div> closings
    # (the component return wrapper)
    parts = template_jsx.rsplit("</div>", 2)
    if len(parts) >= 3:
        return parts[0] + "\n\n" + new_footer + "\n    </div>" + parts[2]

    return template_jsx + "\n" + new_footer


def run_signature_normalize(
    template_jsx: str,
    props_schema: Dict[str, Any],
    document_type: str = "unknown",
    signers: Optional[list] = None,
    output_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Step 7.5: Classify signature pattern, map to pre-built template,
    splice into the template JSX.

    Args:
        template_jsx: Post-processed template JSX from step 7.
        props_schema: Props schema from step 7.
        document_type: Document type string from normalized_data.
        signers: List of signer dicts from normalized_data["signatures"].
        output_dir: Optional directory to persist artifacts.

    Returns:
        dict with keys: template_jsx, props_schema, classification
    """
    # Step 7.5a: Classify
    classification = classify_signature(
        template_jsx=template_jsx,
        document_type=document_type,
        signers=signers,
    )

    # Step 7.5b: Map to pre-built template
    new_footer = build_signature_footer(classification)

    # Splice into full template
    updated_jsx = _replace_footer_in_jsx(template_jsx, new_footer)

    # Persist artifacts if output_dir provided
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "signature_classification.json").write_text(
            json.dumps(classification.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (output_dir / "signature_footer.jsx").write_text(
            new_footer, encoding="utf-8",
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
