"""
V3 Pipeline Orchestrator — Full pipeline or partial step ranges.

Pipeline:
  0_preprocess -> [1a_llamaparse || 1b_kimi_layout] -> 2_claude_merge ->
  [3_validate -> 4_gemini_diagnose -> 5_claude_refine -> 6_refined_validate || 7b_schema_inference] ->
  7c_templatize -> 8_final_output

Parallelization:
  - Steps 1a + 1b run concurrently (both depend only on step 0 output)
  - Step 7b (schema inference) runs concurrently with steps 3-6 (validate+refine loop)
"""

import asyncio
import copy
import json
import logging
import shutil
import time
from pathlib import Path
from typing import Any, Dict, Optional

from .services.templatize_service import run_templatize
# html_preview removed — JSX rendering via JsxPreview.jsx is the sole preview path
from .services.jsx_repair import repair_jsx
from .services.numbering_adapter import detect_numbering_from_parsed_data
from .services.validation_service import run_validation_async, run_revalidation_async
from .graph.nodes.classifier import classify_doc_type
from .exceptions import UnsupportedDocumentException

from shared.constants import TEMPLATE_STORAGE_DIR

logger = logging.getLogger(__name__)

DIR_NAMES = {
    "preprocess": "0_preprocess",
    "llamaparse": "1a_llamaparse",
    "kimi": "1b_kimi_layout",
    "merge": "2_claude_merge",
    "validate": "3_validate",
    "diagnose": "4_gemini_diagnose",
    "refine": "5_claude_refine",
    "refined_validate": "6_refined_validate",
    "templatize": "7_templatize",
    "final": "8_final_output",
}


def _dirs(output_dir: Path) -> dict[str, Path]:
    return {k: output_dir / v for k, v in DIR_NAMES.items()}


def _make_dirs(output_dir: Path):
    for d in _dirs(output_dir).values():
        d.mkdir(parents=True, exist_ok=True)


def log(step: str, msg: str):
    print(f"\n{'=' * 60}")
    print(f"[{step}] {msg}")
    print(f"{'=' * 60}")


def save(directory: Path, name: str, content) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(
        content
        if isinstance(content, str)
        else json.dumps(content, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    print(f"  Saved: {directory.name}/{name} ({path.stat().st_size} bytes)")
    return path


# ─── Individual Steps ─────────────────────────────────────────


async def step_0_preprocess(pdf_path: Path, output_dir: Path, results: dict):
    from .services.preprocessor.preprocessor import Preprocessor

    dirs = _dirs(output_dir)
    log("STEP 0", "Preprocessor — PDF to screenshot")
    t0 = time.time()

    preprocessor = Preprocessor()
    artifacts = await preprocessor.process(source_type="path", source_ref=str(pdf_path))

    shutil.copy2(str(pdf_path), str(dirs["preprocess"] / "source.pdf"))
    shutil.copy2(artifacts.screenshot_ref, str(dirs["preprocess"] / "reference.png"))

    results["job_id"] = artifacts.job_id
    results["timings"]["preprocess"] = round(time.time() - t0, 2)
    results["steps"].append(
        {"step": "preprocess", "status": "ok", "job_id": artifacts.job_id}
    )
    print(f"  job_id: {artifacts.job_id}")
    print(f"  Time: {results['timings']['preprocess']}s")


async def step_1a_llamaparse(pdf_path: Path, output_dir: Path, results: dict) -> dict:
    from .services.llamaparse.client import LlamaParseClient

    dirs = _dirs(output_dir)
    log("STEP 1A", "LlamaParse — Extract structured data from PDF")
    t0 = time.time()

    llama_client = LlamaParseClient()
    parsed_data = await llama_client.parse_pdf(str(pdf_path))

    # Validate page count - only support 1-2 page documents
    page_count = parsed_data.get("pages", 0)
    if page_count > 2:
        raise UnsupportedDocumentException(
            f"Document has {page_count} pages. Only 1-2 page documents are supported.",
            page_count=page_count
        )

    results["timings"]["llamaparse"] = round(time.time() - t0, 2)
    save(dirs["llamaparse"], "parsed_data.json", parsed_data)
    results["steps"].append(
        {"step": "llamaparse", "status": "ok", "pages": parsed_data["pages"]}
    )
    print(
        f"  Pages: {parsed_data['pages']}, Text: {len(parsed_data['raw_text'])} chars"
    )
    print(f"  Time: {results['timings']['llamaparse']}s")
    return parsed_data


async def step_1b_kimi_layout(output_dir: Path, results: dict):
    from .services.kimi.client import KimiClient
    from .prompts.kimi_layout import build_kimi_layout_prompt
    from .graph.models import KimiLayoutOutput

    dirs = _dirs(output_dir)
    log("STEP 1B", "Kimi K2.5 — Generate React layout from screenshot")
    t0 = time.time()

    reference_png = dirs["preprocess"] / "reference.png"
    kimi_client = KimiClient()
    kimi_output: KimiLayoutOutput = await kimi_client.generate_layout(
        str(reference_png), build_kimi_layout_prompt()
    )

    results["timings"]["kimi"] = round(time.time() - t0, 2)
    save(dirs["kimi"], "kimi_response.json", kimi_output.model_dump())
    save(dirs["kimi"], "layout_scaffold.jsx", kimi_output.jsx)
    save(dirs["kimi"], "layout_metadata.json", kimi_output.metadata)
    results["steps"].append(
        {"step": "kimi", "status": "ok", "jsx_length": len(kimi_output.jsx)}
    )
    print(f"  JSX: {len(kimi_output.jsx)} chars | Time: {results['timings']['kimi']}s")
    return kimi_output


def step_2_claude_merge(parsed_data: dict, kimi_output, output_dir: Path, results: dict):
    from .prompts.claude_merge import build_claude_merge_prompt
    from .graph.tools.lookup_component import list_components
    from .graph.models import ClaudeMergeOutput
    from .config.settings import settings
    from util_services.llm_wrapper import invoke_llm

    dirs = _dirs(output_dir)
    log("STEP 2", "Claude — Merge data + layout")
    t0 = time.time()

    merge_prompt = build_claude_merge_prompt(
        parsed_data, list_components(), kimi_output.metadata,
    )
    full_merge_prompt = (
        f"{merge_prompt}\n\n## Layout Scaffold (Kimi):\n```jsx\n{kimi_output.jsx}\n```"
    )

    merge_output: ClaudeMergeOutput = invoke_llm(
        prompt=full_merge_prompt,
        response_model=ClaudeMergeOutput,
        llm_model=settings.CLAUDE_MODEL,
    )

    results["timings"]["claude_merge"] = round(time.time() - t0, 2)
    save(dirs["merge"], "merge_response.json", merge_output.model_dump())
    save(dirs["merge"], "merged_component.jsx", merge_output.merged_jsx)
    results["steps"].append(
        {"step": "claude_merge", "status": "ok", "confidence": merge_output.confidence}
    )
    print(f"  Confidence: {merge_output.confidence} | Issues: {merge_output.issues}")
    print(f"  Time: {results['timings']['claude_merge']}s")
    return merge_output


async def step_3_validate(merged_jsx: str, output_dir: Path, results: dict):
    dirs = _dirs(output_dir)
    log("STEP 3", "Validate — Puppeteer render + pixelmatch diff")

    reference_png = dirs["preprocess"] / "reference.png"
    validate_result = await run_validation_async(merged_jsx, reference_png, dirs["validate"])

    if validate_result is None:
        return None

    results["timings"]["validate"] = validate_result["elapsed"]
    results["steps"].append({
        "step": "validate", "status": "ok",
        "pixel_match_score": validate_result["pixel_match_score"],
        "pixel_diff_pct": round(validate_result["diff_pct"], 2),
    })
    print(f"  Pixel Match: {validate_result['pixel_match_score']:.6f} | Diff%: {validate_result['diff_pct']:.2f}% | Time: {validate_result['elapsed']}s")
    return validate_result


async def steps_4_5_6_refine(
    merged_jsx: str, kimi_metadata: dict, validate_result: dict,
    output_dir: Path, results: dict,
) -> str:
    from .services.gemini.client import GeminiClient
    from .prompts.gemini_interpret import build_gemini_interpret_prompt
    from .prompts.claude_refine import build_claude_refine_prompt
    from .graph.models import ClaudeRefineOutput
    from .config.settings import settings
    from util_services.llm_wrapper import invoke_llm_async

    dirs = _dirs(output_dir)
    pixel_match_score = validate_result["pixel_match_score"]
    diff_pct = validate_result["diff_pct"]
    diff_png = validate_result["diff_png"]
    reference_png = dirs["preprocess"] / "reference.png"

    if pixel_match_score >= settings.PIXEL_MATCH_PASS_THRESHOLD:
        log("SKIP", f"Pixel Match {pixel_match_score:.6f} >= {settings.PIXEL_MATCH_PASS_THRESHOLD} — no refinement needed")
        return merged_jsx

    # Step 4: Gemini Diagnose
    log("STEP 4", f"Gemini — Diagnose (Pixel Match {pixel_match_score:.4f} < {settings.PIXEL_MATCH_PASS_THRESHOLD})")
    t0 = time.time()

    gemini_client = GeminiClient()
    gemini_prompt = (
        f"{build_gemini_interpret_prompt()}\n\n"
        f"## Metrics\n- Pixel Match: {pixel_match_score:.6f}\n- Diff%: {diff_pct:.2f}%\n\n"
        f"Analyze the attached diff image."
    )
    diagnosis = await gemini_client.interpret_diff(str(diff_png), gemini_prompt)

    results["timings"]["gemini"] = round(time.time() - t0, 2)
    save(dirs["diagnose"], "diagnosis.json", diagnosis.model_dump())
    results["steps"].append(
        {"step": "gemini", "status": "ok", "issues_count": len(diagnosis.issues)}
    )
    print(f"  Issues: {len(diagnosis.issues)} | Time: {results['timings']['gemini']}s")
    for i, issue in enumerate(diagnosis.issues):
        print(f"    [{i + 1}] {issue.severity} | {issue.category} | {issue.location}: {issue.description[:80]}")

    # Step 5: Claude Refine
    log("STEP 5", "Claude — Refine based on diagnosis")
    t0 = time.time()

    diagnosis_list = [issue.model_dump() for issue in diagnosis.issues]
    refine_prompt = build_claude_refine_prompt(merged_jsx, diagnosis_list, kimi_metadata)

    refine_output: ClaudeRefineOutput = await invoke_llm_async(
        prompt=refine_prompt,
        response_model=ClaudeRefineOutput,
        llm_model=settings.CLAUDE_MODEL,
    )

    results["timings"]["claude_refine"] = round(time.time() - t0, 2)
    save(dirs["refine"], "refine_response.json", refine_output.model_dump())
    save(dirs["refine"], "refined_component.jsx", refine_output.refined_jsx)
    results["steps"].append({
        "step": "claude_refine", "status": "ok",
        "fixed_issues": refine_output.fixed_issues,
    })
    print(f"  Fixes: {len(refine_output.fixed_issues)} | Time: {results['timings']['claude_refine']}s")

    # Step 6: Re-validate
    log("STEP 6", "Re-render refined JSX + final diff")
    t0 = time.time()

    revalidation = await run_revalidation_async(
        refine_output.refined_jsx, reference_png, dirs["refined_validate"],
    )
    if revalidation:
        print(f"  Refined Pixel Match: {revalidation['pixel_match_score']:.6f} | Improvement: {(revalidation['pixel_match_score'] - pixel_match_score):.6f}")
        results["steps"].append({
            "step": "refined_validate", "status": "ok",
            "pixel_match_score": revalidation["pixel_match_score"],
        })

    results["timings"]["refined_validate"] = round(time.time() - t0, 2)
    return refine_output.refined_jsx


def step_7_templatize(
    best_jsx: str, parsed_data: dict, layout_metadata: dict,
    output_dir: Path, results: dict,
    table_schema=None, numbering_rules=None,
):
    dirs = _dirs(output_dir)
    label = "Templatize (schema pre-computed)" if table_schema else "Templatize"
    log("STEP 7", f"Claude — {label}: strip data, add auto-calculation, interactive inputs")
    t0 = time.time()

    templatize_output = run_templatize(
        merged_jsx=best_jsx,
        parsed_data=parsed_data,
        output_dir=dirs["templatize"],
        layout_metadata=layout_metadata,
        numbering_rules=numbering_rules,
        table_schema=table_schema,
    )

    results["timings"]["templatize"] = round(time.time() - t0, 2)
    results["steps"].append({
        "step": "templatize", "status": "ok",
        "template_length": len(templatize_output.template_jsx),
        "props_count": len(templatize_output.props_schema.get("properties", {})),
    })
    print(f"  Template: {len(templatize_output.template_jsx)} chars")
    print(f"  Props: {len(templatize_output.props_schema.get('properties', {}))} properties")
    print(f"  Time: {results['timings']['templatize']}s")
    return templatize_output


def step_8_final_output(
    template_jsx: str,
    props_schema: dict,
    output_dir: Path,
):
    dirs = _dirs(output_dir)
    log("STEP 8", "Final Output — template.jsx + props_schema.json + template_preview.html")

    # Deep copy props_schema to avoid mutating the caller's dict
    props_schema = copy.deepcopy(props_schema)

    # Sanitize any remaining {{field_name}} literal strings in JSX
    # (LLM sometimes generates these instead of {props.field_name})
    for key in list(props_schema.keys()):
        literal = "{{" + key + "}}"
        if literal in template_jsx:
            template_jsx = template_jsx.replace(literal, "{props." + key + "}")
            log("SANITIZE", f"Converted {literal} → {{props.{key}}} in JSX")

    dirs["final"].mkdir(parents=True, exist_ok=True)

    template_path = dirs["final"] / "template.jsx"
    template_path.write_text(template_jsx, encoding="utf-8")
    print(f"  Saved: {dirs['final'].name}/template.jsx ({template_path.stat().st_size} bytes)")

    schema_path = dirs["final"] / "props_schema.json"
    schema_path.write_text(json.dumps(props_schema, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  Saved: {dirs['final'].name}/props_schema.json ({schema_path.stat().st_size} bytes)")

    return template_jsx, props_schema


def _copy_to_template_storage(
    doc_type: str,
    template_name: str,
    final_dir: Path,
):
    """Copy final .jsx and schema to template_storage/{doc_type}/."""
    storage_dir = TEMPLATE_STORAGE_DIR / doc_type
    storage_dir.mkdir(parents=True, exist_ok=True)

    jsx_src = final_dir / "template.jsx"
    schema_src = final_dir / "props_schema.json"

    safe_name = template_name.replace("/", "_").replace("\\", "_")

    for src, suffix in [(jsx_src, ".jsx"), (schema_src, "_schema.json")]:
        if src.exists():
            dst = storage_dir / f"{safe_name}{suffix}"
            shutil.copy2(str(src), str(dst))
            print(f"  Stored: {dst.relative_to(TEMPLATE_STORAGE_DIR.parent)}")


def _print_output_structure(output_dir: Path):
    dirs = _dirs(output_dir)
    print(f"\n  Output structure:")
    for _, d in sorted(dirs.items()):
        files = [f.name for f in d.iterdir() if f.is_file()] if d.exists() else []
        if files:
            print(f"    {d.name}/")
            for f in sorted(files):
                print(f"      {f}")


# ─── Async Helpers (for parallelization) ─────────────────────


async def _run_schema_inference_async(
    merged_jsx: str, parsed_data: dict, output_dir: Path,
):
    """Async version of Step 7b schema inference — runs during validate+refine."""
    from .prompts.claude_schema_inference import build_schema_inference_prompt
    from .graph.models import InferredTableSchema
    from .config.settings import settings
    from util_services.llm_wrapper import invoke_llm_async

    log("STEP 7b", "Schema Inference (parallel) — extract table columns")
    t0 = time.time()

    prompt = build_schema_inference_prompt(merged_jsx, parsed_data)
    table_schema: InferredTableSchema = await invoke_llm_async(
        prompt=prompt,
        response_model=InferredTableSchema,
        llm_model=settings.CLAUDE_MODEL,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "table_schema.json").write_text(
        json.dumps(table_schema.model_dump(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    elapsed = round(time.time() - t0, 2)
    print(f"  [7b parallel] Schema: {len(table_schema.columns)} columns in {elapsed}s")
    for col in table_schema.columns:
        print(f"       {col.key} ({col.label}) — {col.type}, w-[{col.width_pct}%], editable={col.editable}")

    return table_schema


# ─── XLSX Step 2 Alternative ──────────────────────────────────


def step_2_xlsx_generate(parsed_data: dict, output_dir: Path, results: dict):
    """Generate a React JSX table component directly from parsed Excel data (no Kimi scaffold)."""
    from .prompts.claude_xlsx_generate import build_xlsx_generate_prompt
    from .graph.models import ClaudeMergeOutput
    from .config.settings import settings
    from util_services.llm_wrapper import invoke_llm

    dirs = _dirs(output_dir)
    log("STEP 2 (XLSX)", "Claude — Generate table JSX from Excel data")
    t0 = time.time()

    columns = parsed_data.get("columns", [])
    sample_rows = parsed_data.get("sample_rows", [])

    prompt = build_xlsx_generate_prompt(parsed_data, columns, sample_rows)

    merge_output: ClaudeMergeOutput = invoke_llm(
        prompt=prompt,
        response_model=ClaudeMergeOutput,
        llm_model=settings.CLAUDE_MODEL,
    )

    results["timings"]["xlsx_generate"] = round(time.time() - t0, 2)
    save(dirs["merge"], "merge_response.json", merge_output.model_dump())
    save(dirs["merge"], "merged_component.jsx", merge_output.merged_jsx)
    results["steps"].append(
        {"step": "xlsx_generate", "status": "ok", "confidence": merge_output.confidence}
    )
    print(f"  Confidence: {merge_output.confidence} | Issues: {merge_output.issues}")
    print(f"  Time: {results['timings']['xlsx_generate']}s")
    return merge_output


# ─── Flow Orchestrator ───────────────────────────────────────


async def run_full(
    pdf_path: Path,
    output_dir: Path,
    template_name: Optional[str] = None,
    override_numbering_rules: Optional[Dict[str, Any]] = None,
    job_id: Optional[str] = None,
    skip_aggregation: bool = False,
    source_type: str = "pdf",
):
    """Full pipeline: steps 0 -> 8.

    Args:
        template_name: User-confirmed template name (from Stage 2 flow).
        override_numbering_rules: User-confirmed numbering rules that bypass
            auto-detection. Stored in results for downstream persistence.
        job_id: Optional job ID for progress tracking via job_manager.
        skip_aggregation: If True, skip the post-pipeline aggregation
            (used in batch mode where aggregation runs after all jobs complete).
        source_type: "pdf" or "xlsx" — determines which pipeline branch to use.
    """
    if source_type == "xlsx":
        return await _run_full_xlsx(
            pdf_path, output_dir, template_name,
            override_numbering_rules, job_id, skip_aggregation,
        )

    return await _run_full_pdf(
        pdf_path, output_dir, template_name,
        override_numbering_rules, job_id, skip_aggregation,
    )


_COMPANY_CONTACT_KEYS = ("company_address", "company_phone", "company_fax", "company_email")


def _enrich_parsed_data_from_learned(parsed_data: dict, doc_type: str):
    """Inject company contact fields from _learned.json into parsed_data.

    The XLSX pipeline doesn't extract company contact info (address, phone,
    email) because it only sees table data.  If a prior pipeline run stored
    these values in _learned.json as company_defaults, pull them in so that
    _ensure_footer_contact_bar() can inject the footer contact bar.
    """
    # Skip if parsed_data already has company contact fields
    if any(parsed_data.get(k) for k in _COMPANY_CONTACT_KEYS):
        return

    learned_path = TEMPLATE_STORAGE_DIR / doc_type / "_learned.json"
    if not learned_path.is_file():
        return

    try:
        learned = json.loads(learned_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return

    company_defaults = learned.get("company_defaults", {})
    injected = []
    for key in _COMPANY_CONTACT_KEYS:
        entry = company_defaults.get(key)
        if entry and isinstance(entry.get("value"), str) and entry["value"].strip():
            parsed_data[key] = entry["value"].strip()
            injected.append(key)

    if injected:
        log("ENRICH", f"Injected {len(injected)} company contact field(s) from _learned.json: {injected}")


async def _run_full_xlsx(
    source_path: Path,
    output_dir: Path,
    template_name: Optional[str] = None,
    override_numbering_rules: Optional[Dict[str, Any]] = None,
    job_id: Optional[str] = None,
    skip_aggregation: bool = False,
):
    """XLSX pipeline: parse → generate JSX → templatize → final output.

    Skips: step 0 (screenshot), step 1b (Kimi), steps 3-6 (visual validation).
    """
    from .services.xlsx_parser import parse_xlsx_for_template

    results: Dict[str, Any] = {"steps": [], "timings": {}}
    if template_name:
        results["template_name"] = template_name
    if override_numbering_rules:
        results["override_numbering_rules"] = override_numbering_rules
    total_start = time.time()

    def _progress(step: str):
        if job_id:
            from .services.job_manager import job_manager
            job_manager.update_job(job_id, current_step=step)

    _make_dirs(output_dir)
    dirs = _dirs(output_dir)

    # Step 0 (xlsx): parse excel to structured data (no screenshot)
    _progress("preprocess")
    log("STEP 0 (XLSX)", "Parse Excel spreadsheet")
    t0 = time.time()

    parsed_data = parse_xlsx_for_template(str(source_path))
    save(dirs["preprocess"], "parsed_data.json", parsed_data)
    # Also save to llamaparse dir for consistency with existing artifact layout
    save(dirs["llamaparse"], "parsed_data.json", parsed_data)

    results["timings"]["preprocess"] = round(time.time() - t0, 2)
    results["steps"].append({"step": "preprocess", "status": "ok", "source_type": "xlsx"})
    print(f"  Rows: {parsed_data['metadata']['row_count']}, Cols: {parsed_data['metadata']['col_count']}")
    print(f"  Time: {results['timings']['preprocess']}s")

    # Classify document type from parsed text
    _progress("parsing")
    detected_doc_type = classify_doc_type(parsed_data.get("raw_text", ""))
    results["doc_type"] = detected_doc_type
    log("CLASSIFY", f"Document classified as: {detected_doc_type}")

    # Auto-detect numbering patterns
    if not override_numbering_rules:
        detected_rules = detect_numbering_from_parsed_data(parsed_data, detected_doc_type)
        if detected_rules:
            results["detected_numbering_rules"] = detected_rules
            log("NUMBERING", f"Detected patterns: {list(detected_rules.keys())}")

    # Step 2 (xlsx): generate table JSX directly (replaces merge step)
    _progress("merge")
    merge_output = step_2_xlsx_generate(parsed_data, output_dir, results)
    best_jsx = merge_output.merged_jsx

    # Schema inference (no visual validation to run in parallel with)
    table_schema = None
    if detected_doc_type in ("purchase", "quotation", "invoice"):
        try:
            table_schema = await _run_schema_inference_async(
                merge_output.merged_jsx, parsed_data, dirs["templatize"],
            )
        except Exception as e:
            log("SCHEMA", f"Schema inference failed (non-fatal): {e}")

    # Steps 3-6 skipped for xlsx (no reference image for visual comparison)
    results["steps"].append({"step": "visual_validation", "status": "skipped", "reason": "xlsx_source"})

    # Enrich parsed_data with company contact fields from _learned.json
    # (XLSX pipeline doesn't extract these, but they may exist from prior runs)
    _enrich_parsed_data_from_learned(parsed_data, detected_doc_type)

    # Step 7: templatize (same as PDF)
    _progress("templatize")
    numbering_rules = results.get("override_numbering_rules") or results.get("detected_numbering_rules")
    templatize_output = step_7_templatize(
        best_jsx, parsed_data, None, output_dir, results,
        table_schema=table_schema,
        numbering_rules=numbering_rules,
    )

    # Repair JSX
    jsx_code = templatize_output.template_jsx
    jsx_code, jsx_fixes = repair_jsx(jsx_code)
    if jsx_fixes:
        log("JSX REPAIR", f"Applied {len(jsx_fixes)} fix(es)")
        for fix in jsx_fixes:
            print(f"  * {fix}")

    # Step 8: final output (same as PDF)
    final_jsx, final_schema = step_8_final_output(jsx_code, templatize_output.props_schema, output_dir)
    results["steps"].append({"step": "final_output", "status": "ok"})

    # Copy to template_storage
    storage_name = template_name or source_path.stem
    _copy_to_template_storage(detected_doc_type, storage_name, dirs["final"])

    # Aggregate
    if not skip_aggregation:
        try:
            from feature.document_template_parser.services.template_aggregator import aggregate_schemas
            aggregate_schemas(detected_doc_type)
        except Exception as e:
            log("AGGREGATOR", f"Non-fatal: aggregation failed — {e}")
    else:
        log("AGGREGATOR", "Skipped (batch mode — aggregation deferred)")

    results["result_jsx"] = final_jsx
    results["result_schema"] = final_schema
    results["original_name"] = source_path.stem

    total_time = round(time.time() - total_start, 2)
    results["timings"]["total"] = total_time

    log("DONE", f"XLSX Pipeline Complete in {total_time}s")
    print(f"  Timings: {json.dumps(results['timings'], indent=2)}")
    save(output_dir, "e2e_results.json", results)
    _print_output_structure(output_dir)
    return results


async def _run_full_pdf(
    pdf_path: Path,
    output_dir: Path,
    template_name: Optional[str] = None,
    override_numbering_rules: Optional[Dict[str, Any]] = None,
    job_id: Optional[str] = None,
    skip_aggregation: bool = False,
):
    """Original PDF pipeline: steps 0 -> 8."""
    results: Dict[str, Any] = {"steps": [], "timings": {}}
    if template_name:
        results["template_name"] = template_name
    if override_numbering_rules:
        results["override_numbering_rules"] = override_numbering_rules
    total_start = time.time()

    # Progress helper — updates job_manager when job_id is set
    def _progress(step: str):
        if job_id:
            from .services.job_manager import job_manager
            job_manager.update_job(job_id, current_step=step)

    _make_dirs(output_dir)

    _progress("preprocess")
    await step_0_preprocess(pdf_path, output_dir, results)

    # Steps 1a + 1b in parallel — independent: 1a needs pdf, 1b needs screenshot
    _progress("parsing")

    async def _step_1a_tracked(pdf, out, res):
        result = await step_1a_llamaparse(pdf, out, res)
        _progress("parsing_layout")  # text done, still waiting for layout
        return result

    async def _step_1b_tracked(out, res):
        result = await step_1b_kimi_layout(out, res)
        _progress("parsing_text")  # layout done, still waiting for text
        return result

    try:
        parsed_data, kimi_output = await asyncio.gather(
            _step_1a_tracked(pdf_path, output_dir, results),
            _step_1b_tracked(output_dir, results),
        )
    except Exception as e:
        log("PARSING", f"Analysis failed: {type(e).__name__}: {e}")
        raise RuntimeError(
            f"Document analysis failed: {e}"
        ) from e

    # Classify document type from parsed text (instant, after 1a completes)
    detected_doc_type = classify_doc_type(parsed_data.get("raw_text", ""))
    results["doc_type"] = detected_doc_type
    log("CLASSIFY", f"Document classified as: {detected_doc_type}")

    # Auto-detect numbering patterns from raw text (instant, no LLM call)
    if not override_numbering_rules:
        detected_rules = detect_numbering_from_parsed_data(parsed_data, detected_doc_type)
        if detected_rules:
            results["detected_numbering_rules"] = detected_rules
            log("NUMBERING", f"Detected patterns: {list(detected_rules.keys())}")

    _progress("merge")
    merge_output = step_2_claude_merge(parsed_data, kimi_output, output_dir, results)

    best_jsx = merge_output.merged_jsx

    # Start schema inference early — runs in parallel with validate+refine
    # Safe because 7b only needs merged_jsx (table structure doesn't change during refinement)
    dirs = _dirs(output_dir)
    schema_task = None
    try:
        if detected_doc_type in ("purchase", "quotation", "invoice"):
            schema_task = asyncio.create_task(
                _run_schema_inference_async(merge_output.merged_jsx, parsed_data, dirs["templatize"])
            )

        _progress("validate")
        validate_result = await step_3_validate(best_jsx, output_dir, results)
        if validate_result is None:
            save(output_dir, "e2e_results.json", results)
            return results

        _progress("refine")
        best_jsx = await steps_4_5_6_refine(best_jsx, kimi_output.metadata, validate_result, output_dir, results)

        # Await schema (usually already complete by now — ran during validate+refine)
        table_schema = None
        if schema_task:
            t0_schema_wait = time.time()
            try:
                table_schema = await schema_task
            except Exception as e:
                log("SCHEMA", f"Schema inference failed (non-fatal, will use fallback): {e}")
                table_schema = None
            wait_time = round(time.time() - t0_schema_wait, 2)
            if wait_time > 0.5:
                log("SCHEMA", f"Waited {wait_time}s for schema inference to complete")
            results["timings"]["schema_inference_parallel"] = wait_time
    finally:
        if schema_task and not schema_task.done():
            schema_task.cancel()
            try:
                await schema_task
            except (asyncio.CancelledError, Exception):
                pass

    _progress("templatize")
    numbering_rules = results.get("override_numbering_rules") or results.get("detected_numbering_rules")
    templatize_output = step_7_templatize(
        best_jsx, parsed_data, kimi_output.metadata, output_dir, results,
        table_schema=table_schema,
        numbering_rules=numbering_rules,
    )

    # ── Repair common LLM JSX syntax errors BEFORE final output ──
    jsx_code = templatize_output.template_jsx
    jsx_code, jsx_fixes = repair_jsx(jsx_code)
    if jsx_fixes:
        log("JSX REPAIR", f"Applied {len(jsx_fixes)} fix(es)")
        for fix in jsx_fixes:
            print(f"  * {fix}")

    final_jsx, final_schema = step_8_final_output(jsx_code, templatize_output.props_schema, output_dir)

    results["steps"].append({"step": "final_output", "status": "ok"})

    # ── Copy to template_storage ──
    storage_name = template_name or pdf_path.stem
    _copy_to_template_storage(detected_doc_type, storage_name, dirs["final"])

    # ── Aggregate learned profile from all schemas in this doc_type ──
    if not skip_aggregation:
        try:
            from feature.document_template_parser.services.template_aggregator import aggregate_schemas
            aggregate_schemas(detected_doc_type)
        except Exception as e:
            log("AGGREGATOR", f"Non-fatal: aggregation failed — {e}")
    else:
        log("AGGREGATOR", "Skipped (batch mode — aggregation deferred)")

    # ── Return JSX + schema for frontend review (storage deferred until user confirms) ──
    results["result_jsx"] = final_jsx
    results["result_schema"] = final_schema
    results["original_name"] = pdf_path.stem

    total_time = round(time.time() - total_start, 2)
    results["timings"]["total"] = total_time

    log("DONE", f"E2E Complete in {total_time}s")
    print(f"  Timings: {json.dumps(results['timings'], indent=2)}")
    save(output_dir, "e2e_results.json", results)

    _print_output_structure(output_dir)
    return results
