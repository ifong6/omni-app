"""
Template Parser V2 — Exact replica of run_e2e.py logic, adapted as a callable service.

Pipeline:
  0_preprocess -> 1a_llamaparse -> 1b_kimi_layout -> 2_claude_merge ->
  3_validate -> 4_gemini_diagnose -> 5_claude_refine -> 6_refined_validate ->
  7_templatize -> 8_final_output (template.jsx + props_schema.json)
"""

import json
import subprocess
import time
import logging
from pathlib import Path
from typing import Optional

from .services.preprocessor.preprocessor import (
    Preprocessor,
)
from .services.llamaparse.client import (
    LlamaParseClient,
)
from .services.kimi.client import KimiClient
from .services.gemini.client import GeminiClient
from .prompts.kimi_layout import (
    build_kimi_layout_prompt,
)
from .prompts.gemini_interpret import (
    build_gemini_interpret_prompt,
)
from .prompts.claude_merge import (
    build_claude_merge_prompt,
)
from .prompts.claude_refine import (
    build_claude_refine_prompt,
)
from .graph.tools.lookup_component import (
    list_components,
)
from .graph.models import (
    ClaudeMergeOutput,
    ClaudeRefineOutput,
    KimiLayoutOutput,
)
from .config.settings import settings
from .services.templatize_service import run_templatize
from .services.html_preview import generate_html_preview

try:
    from backend.util_services.llm_wrapper import invoke_llm
except ImportError:
    from util_services.llm_wrapper import invoke_llm

logger = logging.getLogger(__name__)

# Scripts for rendering and diffing
SCRIPTS_DIR = (
    Path(__file__).parent.parent.parent.parent
    / "backend/feature/document_template_parser/scripts"
)
PUPPETEER_SCRIPT = SCRIPTS_DIR / "puppeteer_render.js"
PIXELMATCH_SCRIPT = SCRIPTS_DIR / "pixelmatch_bridge.js"


def log(step, msg):
    print(f"\n{'=' * 60}")
    print(f"[{step}] {msg}")
    print(f"{'=' * 60}")


async def run_pipeline(pdf_path: Optional[Path] = None):
    """
    Run the full E2E pipeline.
    If pdf_path is provided, use it. Otherwise fall back to the default PDF_PATH.
    """
    if pdf_path is None:
        pdf_path = Path(
            "/Users/keven/Desktop/omni-app/tests/template_v3/E2E_test/浚珀-Q-JCP- 25-43-1 長聯建築工程有限公司-A3連接橋D匝道箱樑木模板支撐架計算.pdf"
        )

    results = {"steps": [], "timings": {}}
    total_start = time.time()

    # ─── Step 0: Preprocess ─────────────────────────────
    log("STEP 0", "Preprocessor — PDF to screenshot")
    t0 = time.time()

    preprocessor = Preprocessor()
    artifacts = await preprocessor.process(source_type="path", source_ref=str(pdf_path))

    REFERENCE_PNG = Path(artifacts.screenshot_ref)
    job_dir = settings.STORAGE_ROOT / artifacts.job_id
    results["job_id"] = artifacts.job_id
    results["timings"]["preprocess"] = round(time.time() - t0, 2)
    results["steps"].append(
        {"step": "preprocess", "status": "ok", "job_id": artifacts.job_id}
    )
    print(f"  job_id: {artifacts.job_id}")
    print(f"  Time: {results['timings']['preprocess']}s")

    # ─── Step 1A: LlamaParse ────────────────────────────
    log("STEP 1A", "LlamaParse — Extract structured data from PDF")
    t0 = time.time()

    llama_client = LlamaParseClient()
    parsed_data = await llama_client.parse_pdf(str(pdf_path))

    results["timings"]["llamaparse"] = round(time.time() - t0, 2)
    results["steps"].append(
        {"step": "llamaparse", "status": "ok", "pages": parsed_data["pages"]}
    )
    print(
        f"  Pages: {parsed_data['pages']}, Text: {len(parsed_data['raw_text'])} chars"
    )
    print(f"  Time: {results['timings']['llamaparse']}s")

    # ─── Step 1B: Kimi Layout ──────────────────────────
    log("STEP 1B", "Kimi K2.5 — Generate React layout from screenshot")
    t0 = time.time()

    kimi_client = KimiClient()
    kimi_output: KimiLayoutOutput = await kimi_client.generate_layout(
        str(REFERENCE_PNG), build_kimi_layout_prompt()
    )

    results["timings"]["kimi"] = round(time.time() - t0, 2)
    results["steps"].append(
        {"step": "kimi", "status": "ok", "jsx_length": len(kimi_output.jsx)}
    )
    print(f"  JSX: {len(kimi_output.jsx)} chars | Time: {results['timings']['kimi']}s")

    # ─── Step 2: Claude Merge ──────────────────────────
    log("STEP 2", "Claude — Merge data + layout")
    t0 = time.time()

    from backend.feature.document_template_parser.prompts.claude_merge import (
        build_claude_merge_prompt,
    )
    from backend.feature.document_template_parser.graph.tools.lookup_component import (
        list_components,
    )

    merge_prompt = build_claude_merge_prompt(
        parsed_data,
        list_components(),
        kimi_output.metadata,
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
    results["steps"].append(
        {"step": "claude_merge", "status": "ok", "confidence": merge_output.confidence}
    )
    print(f"  Confidence: {merge_output.confidence} | Issues: {merge_output.issues}")
    print(f"  Time: {results['timings']['claude_merge']}s")

    # ─── Step 3: Validate ──────────────────────────────
    log("STEP 3", "Validate — Puppeteer render + pixelmatch diff")
    t0 = time.time()

    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", suffix=".jsx", delete=False) as jsx_tmp:
        jsx_tmp.write(merge_output.merged_jsx)
        jsx_file = Path(jsx_tmp.name)

    render_png = Path(tempfile.mktemp(suffix=".png"))

    proc = subprocess.run(
        ["node", str(PUPPETEER_SCRIPT), str(jsx_file), str(render_png)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        print(f"  Puppeteer FAILED: {proc.stderr}")
        jsx_file.unlink(missing_ok=True)
        return results

    diff_png = Path(tempfile.mktemp(suffix=".png"))
    proc = subprocess.run(
        [
            "node",
            str(PIXELMATCH_SCRIPT),
            str(REFERENCE_PNG),
            str(render_png),
            str(diff_png),
            "0.1",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        print(f"  pixelmatch FAILED: {proc.stderr}")
        jsx_file.unlink(missing_ok=True)
        render_png.unlink(missing_ok=True)
        return results

    diff_result = json.loads(proc.stdout.strip())
    ssim = diff_result["ssimScore"]
    diff_pct = diff_result["diffRatio"] * 100

    results["timings"]["validate"] = round(time.time() - t0, 2)
    results["steps"].append(
        {
            "step": "validate",
            "status": "ok",
            "ssim_score": ssim,
            "pixel_diff_pct": round(diff_pct, 2),
        }
    )
    print(
        f"  SSIM: {ssim:.6f} | Diff%: {diff_pct:.2f}% | Time: {results['timings']['validate']}s"
    )

    # Clean up temporary files
    jsx_file.unlink(missing_ok=True)
    render_png.unlink(missing_ok=True)

    best_jsx = merge_output.merged_jsx

    # ─── Steps 4-6: Gemini + Refine (if needed) ────────
    if ssim < settings.SSIM_PASS_THRESHOLD:
        log("STEP 4", f"Gemini — Diagnose (SSIM {ssim:.4f} < 0.999)")
        t0 = time.time()

        gemini_client = GeminiClient()
        gemini_prompt = (
            f"{build_gemini_interpret_prompt()}\n\n"
            f"## Metrics\n- SSIM: {ssim:.6f}\n- Diff%: {diff_pct:.2f}%\n\n"
            f"Analyze the attached diff image."
        )
        diagnosis = await gemini_client.interpret_diff(str(diff_png), gemini_prompt)

        results["timings"]["gemini"] = round(time.time() - t0, 2)
        results["steps"].append(
            {"step": "gemini", "status": "ok", "issues_count": len(diagnosis.issues)}
        )
        print(
            f"  Issues: {len(diagnosis.issues)} | Time: {results['timings']['gemini']}s"
        )
        for i, issue in enumerate(diagnosis.issues):
            print(
                f"    [{i + 1}] {issue.severity} | {issue.category} | {issue.location}: {issue.description[:80]}"
            )

        # Step 5: Claude Refine
        log("STEP 5", "Claude — Refine based on diagnosis")
        t0 = time.time()

        from backend.feature.document_template_parser.prompts.claude_refine import (
            build_claude_refine_prompt,
        )

        diagnosis_list = [issue.model_dump() for issue in diagnosis.issues]
        refine_prompt = build_claude_refine_prompt(
            merge_output.merged_jsx,
            diagnosis_list,
            kimi_output.metadata,
        )

        refine_output: ClaudeRefineOutput = invoke_llm(
            prompt=refine_prompt,
            response_model=ClaudeRefineOutput,
            llm_model=settings.CLAUDE_MODEL,
        )

        results["timings"]["claude_refine"] = round(time.time() - t0, 2)
        results["steps"].append(
            {
                "step": "claude_refine",
                "status": "ok",
                "fixed_issues": refine_output.fixed_issues,
            }
        )
        print(
            f"  Fixes: {len(refine_output.fixed_issues)} | Time: {results['timings']['claude_refine']}s"
        )

        best_jsx = refine_output.refined_jsx

        # Step 6: Re-validate
        log("STEP 6", "Re-render refined JSX + final diff")
        t0 = time.time()

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsx", delete=False
        ) as refined_jsx_tmp:
            refined_jsx_tmp.write(refine_output.refined_jsx)
            refined_jsx_file = Path(refined_jsx_tmp.name)

        refined_render_png = Path(tempfile.mktemp(suffix=".png"))

        proc = subprocess.run(
            [
                "node",
                str(PUPPETEER_SCRIPT),
                str(refined_jsx_file),
                str(refined_render_png),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode == 0 and refined_render_png.exists():
            refined_diff_png = Path(tempfile.mktemp(suffix=".png"))
            proc2 = subprocess.run(
                [
                    "node",
                    str(PIXELMATCH_SCRIPT),
                    str(REFERENCE_PNG),
                    str(refined_render_png),
                    str(refined_diff_png),
                    "0.1",
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc2.returncode == 0:
                rd = json.loads(proc2.stdout.strip())
                print(
                    f"  Refined SSIM: {rd['ssimScore']:.6f} | Improvement: {(rd['ssimScore'] - ssim):.6f}"
                )
                results["steps"].append(
                    {
                        "step": "refined_validate",
                        "status": "ok",
                        "ssim_score": rd["ssimScore"],
                    }
                )
                refined_diff_png.unlink(missing_ok=True)

        # Clean up refined validation temporary files
        refined_jsx_file.unlink(missing_ok=True)
        refined_render_png.unlink(missing_ok=True)

        results["timings"]["refined_validate"] = round(time.time() - t0, 2)
    else:
        log("SKIP", f"SSIM {ssim:.6f} >= 0.999 — no refinement needed")

    # Clean up diff_png
    diff_png.unlink(missing_ok=True)

    # ─── Step 7: Templatize ────────────────────────────
    log(
        "STEP 7",
        "Claude — Templatize: strip data, add auto-calculation, interactive inputs",
    )
    t0 = time.time()

    templatize_output = run_templatize(
        merged_jsx=best_jsx,
        parsed_data=parsed_data,
        output_dir=job_dir,
    )

    results["timings"]["templatize"] = round(time.time() - t0, 2)
    results["steps"].append(
        {
            "step": "templatize",
            "status": "ok",
            "template_length": len(templatize_output.template_jsx),
            "props_count": len(templatize_output.props_schema.get("properties", {})),
        }
    )
    print(f"  Template: {len(templatize_output.template_jsx)} chars")
    print(
        f"  Props: {list(templatize_output.props_schema.get('properties', {}).keys())}"
    )
    print(f"  Time: {results['timings']['templatize']}s")

    # ─── Step 8: Final Output ──────────────────────────
    log(
        "STEP 8",
        "Final Output — template.jsx + props_schema.json + template_preview.html",
    )

    results["template_jsx"] = templatize_output.template_jsx
    results["props_schema"] = templatize_output.props_schema
    generate_html_preview(
        templatize_output.template_jsx,
        templatize_output.props_schema,
        job_dir / "template_preview.html",
    )
    results["steps"].append({"step": "final_output", "status": "ok"})

    # ─── Summary ──────────────────────────────────────
    total_time = round(time.time() - total_start, 2)
    results["timings"]["total"] = total_time

    log("DONE", f"E2E Complete in {total_time}s")
    print(f"  Timings: {json.dumps(results['timings'], indent=2)}")

    return results
