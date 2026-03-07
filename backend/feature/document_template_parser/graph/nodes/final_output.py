import asyncio
import glob
import json
from pathlib import Path
from typing import Dict, Any

from ..DocumentState import DocumentState
from ...config.settings import settings


def _build_final_html(template_jsx: str, props_schema: Dict[str, Any]) -> str:
    """
    Wrap the template JSX in a self-contained HTML file with all CDN dependencies.
    Renders in print mode (interactive=false) with default prop values from schema.
    """
    # Build default props from schema
    default_props = {"interactive": False}
    if "properties" in props_schema:
        for key, schema_def in props_schema["properties"].items():
            if key in default_props:
                continue
            prop_type = schema_def.get("type", "string")
            default = schema_def.get("default")
            if default is not None:
                default_props[key] = default
            elif prop_type == "string":
                default_props[key] = ""
            elif prop_type == "number":
                default_props[key] = 0
            elif prop_type == "boolean":
                default_props[key] = False
            elif prop_type == "array":
                default_props[key] = []

    props_json = json.dumps(default_props, ensure_ascii=False)

    # Handle export default pattern — same logic as puppeteer_render.js
    safe_jsx = template_jsx
    safe_jsx = safe_jsx.replace("export default function", "const Document = function")
    safe_jsx = safe_jsx.replace("export default ", "const Document = ")

    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <script src="https://unpkg.com/react@18/umd/react.production.min.js" crossorigin></script>
  <script src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js" crossorigin></script>
  <script src="https://unpkg.com/@babel/standalone@7/babel.min.js"></script>
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    body {{ margin: 0; padding: 0; background: white; }}
    #root {{ width: 210mm; min-height: 297mm; position: relative; }}
    @page {{ size: A4; margin: 0; }}
    @media print {{
      body {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    }}
  </style>
</head>
<body>
  <div id="root"></div>
  <script type="text/babel">
    const {{ useState, useEffect, useMemo, useCallback }} = React;

    // --- TEMPLATE START ---
    {safe_jsx}
    // --- TEMPLATE END ---

    // Mount in print mode with default props
    const rootElement = document.getElementById('root');
    const root = ReactDOM.createRoot(rootElement);

    const defaultProps = {props_json};

    let ComponentToRender = null;
    if (typeof Template !== 'undefined') ComponentToRender = Template;
    else if (typeof Document !== 'undefined' && typeof Document === 'function') ComponentToRender = Document;
    else if (typeof Page !== 'undefined') ComponentToRender = Page;

    if (ComponentToRender) {{
      const Wrapper = () => {{
        const [props, setProps] = useState(defaultProps);
        return <ComponentToRender props={{{{...props, setProps}}}} setProps={{setProps}} />;
      }};
      root.render(<Wrapper />);
    }} else {{
      rootElement.innerHTML = '<div style="color:red; padding: 20px;">Error: No renderable component found.</div>';
    }}
  </script>
</body>
</html>"""


async def final_output(state: DocumentState) -> Dict[str, Any]:
    """
    Step 8: Generate final HTML + PDF output from the post-processed template.
    - Wraps template_jsx in a self-contained HTML file
    - Uses Puppeteer to render the HTML to a high-resolution PDF
    - Cleans up temporary iteration files (render/diff PNGs)
    """
    template_jsx = state.get("template_jsx") or ""
    props_schema = state.get("props_schema") or {}
    job_id = state["job_id"]

    job_dir = settings.STORAGE_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build self-contained HTML
    html_content = _build_final_html(template_jsx, props_schema)
    html_path = job_dir / "final_output.html"
    html_path.write_text(html_content, encoding="utf-8")
    print(f"[FINAL_OUTPUT] Saved final_output.html ({len(html_content)} chars)")

    # 2. Generate PDF via Puppeteer
    pdf_path = job_dir / "final_output.pdf"
    script_path = Path(__file__).parent.parent.parent / "scripts" / "puppeteer_pdf.js"
    if not script_path.exists():
        script_path = settings.STORAGE_ROOT.parent / "scripts" / "puppeteer_pdf.js"

    cmd = ["node", str(script_path), str(html_path), str(pdf_path)]

    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()

    if process.returncode != 0:
        error_msg = stderr.decode().strip()
        print(f"[FINAL_OUTPUT] PDF generation failed: {error_msg}")
        # Non-fatal — continue with HTML only
        pdf_ref = None
    elif not pdf_path.exists():
        print("[FINAL_OUTPUT] Puppeteer finished but PDF file missing")
        pdf_ref = None
    else:
        pdf_ref = str(pdf_path.absolute())
        print(f"[FINAL_OUTPUT] Generated PDF: {pdf_ref}")

    # 3. Cleanup temporary iteration files
    cleanup_patterns = [
        str(job_dir / "render_iter_*.jsx"),
        str(job_dir / "render_iter_*.png"),
        str(job_dir / "diff_iter_*.png"),
    ]
    cleaned = 0
    for pattern in cleanup_patterns:
        for temp_file in glob.glob(pattern):
            try:
                Path(temp_file).unlink()
                cleaned += 1
            except OSError:
                pass

    if cleaned:
        print(f"[FINAL_OUTPUT] Cleaned up {cleaned} temporary file(s)")

    return {
        "final_html_ref": str(html_path.absolute()),
        "final_pdf_ref": pdf_ref,
        "metadata": {
            **state.get("metadata", {}),
            "pdf_generated": pdf_ref is not None,
            "temp_files_cleaned": cleaned,
        },
    }
