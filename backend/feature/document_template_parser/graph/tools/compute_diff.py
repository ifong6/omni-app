import subprocess
import asyncio
import json
from pathlib import Path
from ...config.settings import settings

async def compute_diff_image(reference_path: str, rendered_path: str, output_path: str) -> dict:
    """
    Compares two images using pixelmatch.
    Returns dictionary with diff metrics.
    """
    
    script_path = settings.PIXELMATCH_BRIDGE_SCRIPT
    if not script_path.exists():
        # Fallback relative path for dev
        script_path = Path(__file__).parent.parent.parent / "scripts/pixelmatch_bridge.js"
    
    cmd = [
        "node",
        str(script_path),
        str(reference_path),
        str(rendered_path),
        str(output_path),
        str(settings.PIXELMATCH_THRESHOLD)
    ]
    
    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    
    stdout, stderr = await process.communicate()
    
    if process.returncode != 0:
        raise RuntimeError(f"pixelmatch failed: {stderr.decode()}")
    
    try:
        result = json.loads(stdout.decode().strip())
        result["diff_image_ref"] = output_path
        return result
    except json.JSONDecodeError:
        raise RuntimeError(f"pixelmatch output invalid: {stdout.decode()}")
