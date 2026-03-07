import subprocess
import asyncio
from pathlib import Path
from ...config.settings import settings

async def render_jsx(jsx_code: str, job_id: str, iteration: int = 0) -> str:
    """
    Renders JSX code to a PNG screenshot using Puppeteer.
    Returns the absolute path to the screenshot.
    """
    
    storage_dir = settings.STORAGE_ROOT / job_id
    storage_dir.mkdir(parents=True, exist_ok=True)
    
    # Save JSX to a temp file
    jsx_file = storage_dir / f"render_iter_{iteration}.jsx"
    jsx_file.write_text(jsx_code)
    
    output_png = storage_dir / f"render_iter_{iteration}.png"
    
    script_path = settings.PUPPETEER_RENDER_SCRIPT
    if not script_path.exists():
        # Fallback relative path for dev
        script_path = Path(__file__).parent.parent.parent / "scripts/puppeteer_render.js"
    
    cmd = [
        "node",
        str(script_path),
        str(jsx_file),
        str(output_png)
    ]
    
    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )
    
    stdout, stderr = await process.communicate()
    
    if process.returncode != 0:
        raise RuntimeError(f"Puppeteer failed: {stderr.decode()}")
        
    if not output_png.exists():
        raise RuntimeError("Puppeteer finished but output file missing.")
        
    return str(output_png.absolute())
