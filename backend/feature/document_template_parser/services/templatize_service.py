"""
Templatize Service — standalone function for Step 7 (templatize).
Orchestrates the 7b→7c→7d sub-pipeline:
  7b: Schema Inference (LLM) — extract table columns, types, widths, calculations
  7c: Templatize (LLM) — generate template using inferred schema as contract
  7d: Table Normalization — deterministic post-processing for table structure
"""

import json
from pathlib import Path
from typing import Optional

try:
    from backend.util_services.llm_wrapper import invoke_llm
except ImportError:
    from util_services.llm_wrapper import invoke_llm

from ..prompts.claude_templatize import build_claude_templatize_prompt
from ..prompts.claude_schema_inference import build_schema_inference_prompt
from ..graph.models import ClaudeTemplatizeOutput, InferredTableSchema
from ..graph.nodes.post_process import post_process_template_payload
from .signature_normalizer import run_signature_normalize
from ..config.settings import settings

# Document types that use the schema-inference sub-pipeline
_SCHEMA_INFERENCE_TYPES = {"purchase_order"}

# Heuristic keywords to detect document type from JSX when parsed_data lacks it
_DOC_TYPE_KEYWORDS = {
    "purchase_order": [
        "purchase order", "p.o.", "po no", "po number",
        "採購單", "采购单", "采购订单", "訂購單", "订购单",
    ],
}


def _run_schema_inference(
    merged_jsx: str,
    parsed_data: dict,
    output_dir: Path,
) -> InferredTableSchema:
    """Step 7b: Infer table schema from merged JSX."""
    prompt = build_schema_inference_prompt(merged_jsx, parsed_data)

    table_schema: InferredTableSchema = invoke_llm(
        prompt=prompt,
        response_model=InferredTableSchema,
        llm_model=settings.CLAUDE_MODEL,
    )

    # Save artifact for debugging
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "table_schema.json").write_text(
            json.dumps(table_schema.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"  [7b] Saved table_schema.json ({len(table_schema.columns)} columns)")
        for col in table_schema.columns:
            print(f"       {col.key} ({col.label}) — {col.type}, w-[{col.width_pct}%], editable={col.editable}")

    return table_schema


def run_templatize(
    merged_jsx: str,
    parsed_data: dict,
    output_dir: Path,
    validation_report: Optional[dict] = None,
    layout_metadata: Optional[dict] = None,
) -> ClaudeTemplatizeOutput:
    """
    Run the templatize step: build prompt, call Claude, save artifacts.

    For supported document types (purchase_order), this runs the 7b→7c→7d
    sub-pipeline with schema inference. For other types, falls back to the
    generic single-prompt approach.

    Args:
        merged_jsx: The merged/refined JSX from earlier pipeline steps.
        parsed_data: Normalized document data (fields, line items, etc.).
        output_dir: Directory to save template.jsx and props_schema.json.
        validation_report: Optional validation report from visual diff step.
        layout_metadata: Optional kimi layout metadata with authoritative style info.

    Returns:
        ClaudeTemplatizeOutput with template_jsx and props_schema.
    """
    document_type = parsed_data.get("document_type") or "unknown"
    table_schema = None

    # Fallback: detect document type from JSX content if not in parsed_data
    if document_type in ("unknown", "other", None):
        jsx_lower = merged_jsx.lower()
        for dtype, keywords in _DOC_TYPE_KEYWORDS.items():
            if any(kw in jsx_lower for kw in keywords):
                document_type = dtype
                print(f"  [7a] Auto-detected document_type: {document_type} (from JSX keywords)")
                break

    # Step 7b: Schema Inference (only for supported document types)
    if document_type in _SCHEMA_INFERENCE_TYPES:
        print(f"  [7b] Running schema inference for {document_type}...")
        table_schema = _run_schema_inference(merged_jsx, parsed_data, output_dir)
    else:
        print(f"  [7b] Skipping schema inference for {document_type} (not yet supported)")

    # Step 7c: Templatize (with schema contract when available)
    prompt = build_claude_templatize_prompt(
        merged_jsx, parsed_data, validation_report or {},
        layout_metadata, table_schema=table_schema,
    )

    response: ClaudeTemplatizeOutput = invoke_llm(
        prompt=prompt,
        response_model=ClaudeTemplatizeOutput,
        llm_model=settings.CLAUDE_MODEL,
    )

    # Step 7d: Table Normalization (deterministic post-processing)
    processed = post_process_template_payload(
        template_jsx=response.template_jsx,
        props_schema=response.props_schema,
        layout_metadata=layout_metadata,
        table_schema=table_schema,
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
