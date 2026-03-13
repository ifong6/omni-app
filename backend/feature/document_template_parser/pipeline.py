"""
V3 Pipeline Orchestrator — Full pipeline or partial step ranges.

Pipeline:
  0_preprocess -> 1a_llamaparse -> 1b_kimi_layout -> 2_claude_merge ->
  3_validate -> 4_gemini_diagnose -> 5_claude_refine -> 6_refined_validate ->
  7_templatize -> 7_5_signature -> 8_final_output
"""

import json
import shutil
import subprocess
import time
from pathlib import Path

from .services.templatize_service import run_templatize
from .services.signature_normalizer import run_signature_normalize
from .services.html_preview import generate_html_preview
from .services.jsx_repair import repair_jsx
from .graph.nodes.classifier import classify_doc_type

from shared.constants import TEMPLATE_STORAGE_DIR as _TEMPLATE_STORAGE_DIR

SCRIPTS_DIR = Path(__file__).parent / "scripts"
PUPPETEER_SCRIPT = SCRIPTS_DIR / "puppeteer_render.js"
PIXELMATCH_SCRIPT = SCRIPTS_DIR / "pixelmatch_bridge.js"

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
    "signature": "7_5_signature",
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
        else json.dumps(content, indent=2, ensure_ascii=False, default=str)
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


def step_3_validate(merged_jsx: str, output_dir: Path, results: dict):
    dirs = _dirs(output_dir)
    log("STEP 3", "Validate — Puppeteer render + pixelmatch diff")
    t0 = time.time()

    reference_png = dirs["preprocess"] / "reference.png"
    jsx_file = dirs["validate"] / "render_input.jsx"
    jsx_file.write_text(merged_jsx)
    render_png = dirs["validate"] / "render_output.png"

    proc = subprocess.run(
        ["node", str(PUPPETEER_SCRIPT), str(jsx_file), str(render_png)],
        capture_output=True, text=True, timeout=30,
    )
    if proc.returncode != 0:
        print(f"  Puppeteer FAILED: {proc.stderr}")
        return None

    diff_png = dirs["validate"] / "diff_overlay.png"
    proc = subprocess.run(
        ["node", str(PIXELMATCH_SCRIPT), str(reference_png), str(render_png), str(diff_png), "0.1"],
        capture_output=True, text=True, timeout=30,
    )
    if proc.returncode != 0:
        print(f"  pixelmatch FAILED: {proc.stderr}")
        return None

    diff_result = json.loads(proc.stdout.strip())
    ssim = diff_result["ssimScore"]
    diff_pct = diff_result["diffRatio"] * 100

    results["timings"]["validate"] = round(time.time() - t0, 2)
    results["steps"].append({
        "step": "validate", "status": "ok",
        "ssim_score": ssim, "pixel_diff_pct": round(diff_pct, 2),
    })
    print(f"  SSIM: {ssim:.6f} | Diff%: {diff_pct:.2f}% | Time: {results['timings']['validate']}s")
    return {"ssim": ssim, "diff_pct": diff_pct, "diff_png": diff_png}


async def steps_4_5_6_refine(
    merged_jsx: str, kimi_metadata: dict, validate_result: dict,
    output_dir: Path, results: dict,
) -> str:
    from .services.gemini.client import GeminiClient
    from .prompts.gemini_interpret import build_gemini_interpret_prompt
    from .prompts.claude_refine import build_claude_refine_prompt
    from .graph.models import ClaudeRefineOutput
    from .config.settings import settings
    from util_services.llm_wrapper import invoke_llm

    dirs = _dirs(output_dir)
    ssim = validate_result["ssim"]
    diff_pct = validate_result["diff_pct"]
    diff_png = validate_result["diff_png"]
    reference_png = dirs["preprocess"] / "reference.png"

    if ssim >= settings.SSIM_PASS_THRESHOLD:
        log("SKIP", f"SSIM {ssim:.6f} >= {settings.SSIM_PASS_THRESHOLD} — no refinement needed")
        return merged_jsx

    # Step 4: Gemini Diagnose
    log("STEP 4", f"Gemini — Diagnose (SSIM {ssim:.4f} < {settings.SSIM_PASS_THRESHOLD})")
    t0 = time.time()

    gemini_client = GeminiClient()
    gemini_prompt = (
        f"{build_gemini_interpret_prompt()}\n\n"
        f"## Metrics\n- SSIM: {ssim:.6f}\n- Diff%: {diff_pct:.2f}%\n\n"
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

    refine_output: ClaudeRefineOutput = invoke_llm(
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

    refined_jsx_file = dirs["refined_validate"] / "render_input.jsx"
    refined_jsx_file.write_text(refine_output.refined_jsx)
    refined_render_png = dirs["refined_validate"] / "render_output.png"

    proc = subprocess.run(
        ["node", str(PUPPETEER_SCRIPT), str(refined_jsx_file), str(refined_render_png)],
        capture_output=True, text=True, timeout=30,
    )
    if proc.returncode == 0 and refined_render_png.exists():
        refined_diff_png = dirs["refined_validate"] / "diff_overlay.png"
        proc2 = subprocess.run(
            ["node", str(PIXELMATCH_SCRIPT), str(reference_png), str(refined_render_png), str(refined_diff_png), "0.1"],
            capture_output=True, text=True, timeout=30,
        )
        if proc2.returncode == 0:
            rd = json.loads(proc2.stdout.strip())
            print(f"  Refined SSIM: {rd['ssimScore']:.6f} | Improvement: {(rd['ssimScore'] - ssim):.6f}")
            results["steps"].append({
                "step": "refined_validate", "status": "ok", "ssim_score": rd["ssimScore"],
            })

    results["timings"]["refined_validate"] = round(time.time() - t0, 2)
    return refine_output.refined_jsx


def step_7_templatize(best_jsx: str, parsed_data: dict, layout_metadata: dict, output_dir: Path, results: dict):
    dirs = _dirs(output_dir)
    log("STEP 7", "Claude — Templatize: strip data, add auto-calculation, interactive inputs")
    t0 = time.time()

    templatize_output = run_templatize(
        merged_jsx=best_jsx,
        parsed_data=parsed_data,
        output_dir=dirs["templatize"],
        layout_metadata=layout_metadata,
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


def step_7_5_signature(template_jsx: str, props_schema: dict, parsed_data: dict, output_dir: Path, results: dict):
    dirs = _dirs(output_dir)
    log("STEP 7.5", "Signature — Classify pattern + validate")
    t0 = time.time()

    sig_result = run_signature_normalize(
        template_jsx=template_jsx,
        props_schema=props_schema,
        document_type=parsed_data.get("document_type", "unknown"),
        signers=parsed_data.get("signatures", []),
        output_dir=dirs["signature"],
    )

    results["timings"]["signature"] = round(time.time() - t0, 2)

    dirs["signature"].mkdir(parents=True, exist_ok=True)
    (dirs["signature"] / "template.jsx").write_text(sig_result["template_jsx"], encoding="utf-8")
    generate_html_preview(
        sig_result["template_jsx"], sig_result["props_schema"],
        dirs["signature"] / "template_preview.html",
    )

    classification = sig_result["classification"]
    results["steps"].append({
        "step": "signature", "status": "ok",
        "pattern": classification["pattern"],
        "fields": [f["field_key"] for f in classification["fields"]],
        "has_company_stamp": classification["has_company_stamp"],
    })
    print(f"  Pattern: {classification['pattern']}")
    print(f"  Fields: {[f['field_key'] for f in classification['fields']]}")
    print(f"  Has company stamp: {classification['has_company_stamp']}")
    print(f"  Time: {results['timings']['signature']}s")
    return sig_result


def step_8_final_output(template_jsx: str, props_schema: dict, output_dir: Path):
    dirs = _dirs(output_dir)
    log("STEP 8", "Final Output — template.jsx + props_schema.json + template_preview.html")

    dirs["final"].mkdir(parents=True, exist_ok=True)

    template_path = dirs["final"] / "template.jsx"
    template_path.write_text(template_jsx, encoding="utf-8")
    print(f"  Saved: {dirs['final'].name}/template.jsx ({template_path.stat().st_size} bytes)")

    schema_path = dirs["final"] / "props_schema.json"
    schema_path.write_text(json.dumps(props_schema, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  Saved: {dirs['final'].name}/props_schema.json ({schema_path.stat().st_size} bytes)")

    generate_html_preview(template_jsx, props_schema, dirs["final"] / "template_preview.html")


def _print_output_structure(output_dir: Path):
    dirs = _dirs(output_dir)
    print(f"\n  Output structure:")
    for _, d in sorted(dirs.items()):
        files = [f.name for f in d.iterdir() if f.is_file()] if d.exists() else []
        if files:
            print(f"    {d.name}/")
            for f in sorted(files):
                print(f"      {f}")


# ─── Flow Orchestrators ──────────────────────────────────────


async def run_full(pdf_path: Path, output_dir: Path):
    """Full pipeline: steps 0 → 8."""
    results = {"steps": [], "timings": {}}
    total_start = time.time()

    _make_dirs(output_dir)

    await step_0_preprocess(pdf_path, output_dir, results)
    parsed_data = await step_1a_llamaparse(pdf_path, output_dir, results)

    # Classify document type from parsed text
    detected_doc_type = classify_doc_type(parsed_data.get("raw_text", ""))
    results["doc_type"] = detected_doc_type
    log("CLASSIFY", f"Document classified as: {detected_doc_type}")

    kimi_output = await step_1b_kimi_layout(output_dir, results)
    merge_output = step_2_claude_merge(parsed_data, kimi_output, output_dir, results)

    best_jsx = merge_output.merged_jsx

    validate_result = step_3_validate(best_jsx, output_dir, results)
    if validate_result is None:
        save(output_dir, "e2e_results.json", results)
        return results

    best_jsx = await steps_4_5_6_refine(best_jsx, kimi_output.metadata, validate_result, output_dir, results)

    templatize_output = step_7_templatize(best_jsx, parsed_data, kimi_output.metadata, output_dir, results)
    sig_result = step_7_5_signature(templatize_output.template_jsx, templatize_output.props_schema, parsed_data, output_dir, results)
    step_8_final_output(sig_result["template_jsx"], sig_result["props_schema"], output_dir)

    results["steps"].append({"step": "final_output", "status": "ok"})

    # ── Repair common LLM JSX syntax errors ──
    jsx_code = sig_result["template_jsx"]
    jsx_code, jsx_fixes = repair_jsx(jsx_code)
    if jsx_fixes:
        log("JSX REPAIR", f"Applied {len(jsx_fixes)} fix(es)")
        for fix in jsx_fixes:
            print(f"  • {fix}")

    # ── Persist JSX to template_storage/ (survives temp-dir cleanup) ──
    original_name = pdf_path.stem
    storage_dir = _TEMPLATE_STORAGE_DIR / detected_doc_type
    storage_dir.mkdir(parents=True, exist_ok=True)
    jsx_storage_path = storage_dir / f"{original_name}.jsx"
    jsx_storage_path.write_text(jsx_code, encoding="utf-8")
    results["jsx_storage_path"] = str(jsx_storage_path)
    log("SAVE", f"Stored {jsx_storage_path.name} ({jsx_storage_path.stat().st_size} bytes) → {storage_dir}")

    # ── Persist props_schema alongside JSX (used by template filler service) ──
    schema_storage_path = storage_dir / f"{original_name}.schema.json"
    schema_storage_path.write_text(
        json.dumps(sig_result["props_schema"], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    results["schema_storage_path"] = str(schema_storage_path)
    log("SAVE", f"Stored {schema_storage_path.name} ({schema_storage_path.stat().st_size} bytes) → {storage_dir}")

    total_time = round(time.time() - total_start, 2)
    results["timings"]["total"] = total_time

    log("DONE", f"E2E Complete in {total_time}s")
    print(f"  Timings: {json.dumps(results['timings'], indent=2)}")
    save(output_dir, "e2e_results.json", results)

    _print_output_structure(output_dir)
    return results


