"""
Validation Service — Puppeteer render + pixelmatch visual diff.

Provides async subprocess execution for rendering JSX to PNG
and computing pixel-level diffs against reference screenshots.
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Any, Dict, Optional

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
PUPPETEER_SCRIPT = SCRIPTS_DIR / "puppeteer_render.js"
PIXELMATCH_SCRIPT = SCRIPTS_DIR / "pixelmatch_bridge.js"


async def _run_subprocess_async(*args, timeout: int = 30):
    """Run a subprocess without blocking the event loop."""
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.communicate()
        return type("Proc", (), {"returncode": -1, "stdout": "", "stderr": "timeout"})()

    return type("Proc", (), {
        "returncode": proc.returncode,
        "stdout": stdout.decode() if stdout else "",
        "stderr": stderr.decode() if stderr else "",
    })()


async def run_validation_async(
    jsx: str,
    reference_png: Path,
    output_dir: Path,
    threshold: str = "0.1",
) -> Optional[Dict[str, Any]]:
    """
    Render JSX via Puppeteer, compute pixelmatch diff against reference.

    Returns dict with pixel_match_score, diff_pct, diff_png, elapsed
    or None if rendering failed.
    """
    t0 = time.time()
    output_dir.mkdir(parents=True, exist_ok=True)

    jsx_file = output_dir / "render_input.jsx"
    jsx_file.write_text(jsx, encoding="utf-8")
    render_png = output_dir / "render_output.png"

    # Puppeteer render
    proc = await _run_subprocess_async(
        "node", str(PUPPETEER_SCRIPT), str(jsx_file), str(render_png),
        timeout=30,
    )
    if proc.returncode != 0:
        print(f"  Puppeteer FAILED: {proc.stderr}")
        return None

    # Pixelmatch diff
    diff_png = output_dir / "diff_overlay.png"
    proc = await _run_subprocess_async(
        "node", str(PIXELMATCH_SCRIPT),
        str(reference_png), str(render_png), str(diff_png), threshold,
        timeout=30,
    )
    if proc.returncode != 0:
        print(f"  pixelmatch FAILED: {proc.stderr}")
        return None

    diff_result = json.loads(proc.stdout.strip())
    elapsed = round(time.time() - t0, 2)

    return {
        "pixel_match_score": diff_result["pixelMatchScore"],
        "diff_pct": diff_result["diffRatio"] * 100,
        "diff_png": diff_png,
        "elapsed": elapsed,
    }


async def run_revalidation_async(
    refined_jsx: str,
    reference_png: Path,
    output_dir: Path,
    threshold: str = "0.1",
) -> Optional[Dict[str, Any]]:
    """
    Re-render refined JSX and compute diff. Same as run_validation_async
    but named distinctly for clarity in the pipeline.
    """
    return await run_validation_async(
        refined_jsx, reference_png, output_dir, threshold,
    )
