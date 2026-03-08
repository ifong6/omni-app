"""
Templatize Service — standalone function for Step 7 (templatize).
Encapsulates prompt building, LLM call, and artifact persistence.
"""

import json
from pathlib import Path
from typing import Dict, Optional

try:
    from backend.util_services.llm_wrapper import invoke_llm
except ImportError:
    from util_services.llm_wrapper import invoke_llm

from ..prompts.claude_templatize import build_claude_templatize_prompt
from ..graph.models import ClaudeTemplatizeOutput
from ..graph.nodes.post_process import post_process_template_payload
from .signature_normalizer import run_signature_normalize
from ..config.settings import settings


def run_templatize(
    merged_jsx: str,
    parsed_data: dict,
    output_dir: Path,
    validation_report: Optional[dict] = None,
    layout_metadata: Optional[dict] = None,
) -> ClaudeTemplatizeOutput:
    """
    Run the templatize step: build prompt, call Claude, save artifacts.

    Args:
        merged_jsx: The merged/refined JSX from earlier pipeline steps.
        parsed_data: Normalized document data (fields, line items, etc.).
        output_dir: Directory to save template.jsx and props_schema.json.
        validation_report: Optional validation report from visual diff step.
        layout_metadata: Optional kimi layout metadata with authoritative style info.

    Returns:
        ClaudeTemplatizeOutput with template_jsx and props_schema.
    """
    prompt = build_claude_templatize_prompt(
        merged_jsx, parsed_data, validation_report or {}, layout_metadata
    )

    response: ClaudeTemplatizeOutput = invoke_llm(
        prompt=prompt,
        response_model=ClaudeTemplatizeOutput,
        llm_model=settings.CLAUDE_MODEL,
    )

    processed = post_process_template_payload(
        template_jsx=response.template_jsx,
        props_schema=response.props_schema,
        layout_metadata=layout_metadata,
    )

    # Step 7.5: Classify signature pattern and replace with pre-built template
    sig_result = run_signature_normalize(
        template_jsx=processed["template_jsx"],
        props_schema=processed["props_schema"],
        document_type=parsed_data.get("document_type", "unknown"),
        signers=parsed_data.get("signatures", []),
        output_dir=output_dir / "7_5_signature" if output_dir else None,
    )

    response = ClaudeTemplatizeOutput(
        template_jsx=sig_result["template_jsx"],
        props_schema=sig_result["props_schema"],
    )

    # Persist artifacts
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "template.jsx").write_text(response.template_jsx, encoding="utf-8")
    (output_dir / "props_schema.json").write_text(
        json.dumps(response.props_schema, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(
        f"[TEMPLATIZE] Saved template.jsx ({len(response.template_jsx)} chars) "
        f"and props_schema.json ({len(response.props_schema.get('properties', {}))} props)"
    )
    print(f"  Props: {list(response.props_schema.get('properties', {}).keys())}")

    return response
