import os
import re
import shutil
import subprocess
import json
import fitz  # PyMuPDF
from pathlib import Path
from openai import OpenAI
from llama_parse import LlamaParse
from dotenv import load_dotenv

# ── Load env ──────────────────────────────────────────────────────────────
_repo_root = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=_repo_root / ".env.local", override=True)

# ══════════════════════════════════════════════════════════════════════════
# PIPELINE FLOW
# ══════════════════════════════════════════════════════════════════════════
#
#  ┌─────────────────────────────────────────────────────────────────────┐
#  │  STAGE 1 — VisualRenderer.run_pdf2htmlex()                         │
#  │  ────────────────────────────────────────────────────────────────── │
#  │  INPUT:  test_files/test_pdf.pdf                                   │
#  │  HOW:    Docker runs pdf2htmlEX to convert PDF → pixel-perfect HTML│
#  │          → subprocess runs Docker container → writes layout.html    │
#  │          → verify output exists, patch CSS keyframes bug            │
#  │  OUTPUT: output_files/pdf2htmlEX_llama_pipeline/layout.html  ◄──── │
#  │          (this is the FINAL result)                                 │
#  └─────────────────────────────────────────────────────────────────────┘
#
#                                    │
#                                    ▼
#  ┌─────────────────────────────────────────────────────────────────────┐
#  │  STAGE 1.5 — VisualRenderer.get_image_metadata()                   │
#  │  ────────────────────────────────────────────────────────────────── │
#  │  INPUT:  test_files/test_pdf.pdf                                   │
#  │  HOW:    PyMuPDF extracts image bounding boxes from the PDF        │
#  │  OUTPUT: list of {page, bbox, width, height} dicts                 │
#  └─────────────────────────────────────────────────────────────────────┘
#                                    │
#                                    ▼
#  ┌─────────────────────────────────────────────────────────────────────┐
#  │  STAGE 2 — SemanticAnalyzer.analyze()                              │
#  │  ────────────────────────────────────────────────────────────────── │
#  │  INPUT:  test_files/test_pdf.pdf                                   │
#  │  HOW:    LlamaParse API extracts semantic structure (tables, etc.)  │
#  │  OUTPUT: JSON with headers, tables, paragraphs identified          │
#  └─────────────────────────────────────────────────────────────────────┘
#                                    │
#                                    ▼
#  ┌─────────────────────────────────────────────────────────────────────┐
#  │  STAGE 3 — GPTMerger.merge()                                       │
#  │  ────────────────────────────────────────────────────────────────── │
#  │  INPUTS: layout.html <body> + LlamaParse JSON + image bboxes       │
#  │  HOW:    GPT-4o-mini merges visual layout with semantic structure   │
#  │  OUTPUT: refined HTML (returned, not saved to file)                 │
#  └─────────────────────────────────────────────────────────────────────┘
#
#  NOTE: Stage 4 (save final_restored_output.html) has been removed.
#        layout.html is the final result.
#
# ==========================================
# 1. VISUAL RENDERER (pdf2htmlEX + PyMuPDF)
# ==========================================
_tests_dir = os.path.dirname(os.path.abspath(__file__))
_default_output_dir = os.path.join(_tests_dir, "output_files", "pdf2htmlEX_llama_pipeline")


class VisualRenderer:
    def __init__(self, input_pdf, output_dir=None):
        self.input_pdf = input_pdf
        self.output_dir = output_dir or _default_output_dir
        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)

    # Docker image for pdf2htmlEX (official, compatible with modern Docker/containerd v2)
    DOCKER_IMAGE = "pdf2htmlex/pdf2htmlex:0.18.8.rc2-master-20200820-ubuntu-20.04-x86_64"

    def run_pdf2htmlex(self):
        """Generates pixel-perfect HTML skeleton via Docker (pdf2htmlex/pdf2htmlex)."""
        print("[*] Stage 1: Running pdf2htmlEX via Docker...")

        input_dir = os.path.dirname(os.path.abspath(self.input_pdf))
        input_filename = os.path.basename(self.input_pdf)
        output_filename = "layout.html"

        cmd = [
            "docker", "run", "--rm",
            "--platform", "linux/amd64",
            "-v", f"{input_dir}:/pdf_input",
            "-v", f"{os.path.abspath(self.output_dir)}:/pdf_output",
            self.DOCKER_IMAGE,
            "--zoom", "1.3",
            "--dest-dir", "/pdf_output",
            f"/pdf_input/{input_filename}",
            output_filename
        ]
        try:
            print(f"    Running: {' '.join(cmd)}")
            result = subprocess.run(cmd, check=True, capture_output=True, text=True)
            if result.stdout:
                print(f"    stdout: {result.stdout}")
            output_path = os.path.join(self.output_dir, output_filename)
            if os.path.exists(output_path):
                self._fix_css(output_path)
                return output_path
            print("[-] Warning: Expected output not found. Files in output dir:")
            for f in os.listdir(self.output_dir):
                print(f"      {f}")
            return None
        except subprocess.CalledProcessError as e:
            print(f"Error running pdf2htmlEX: {e}")
            if e.stderr:
                print(f"    stderr: {e.stderr}")
            return None

    @staticmethod
    def _fix_css(html_path):
        """Fix known CSS issues in pdf2htmlEX output (e.g. bare `0` keyframe selectors)."""
        with open(html_path, "r", encoding="utf-8") as f:
            content = f.read()
        # pdf2htmlEX minifier emits `0{` instead of `0%{` inside @keyframes
        fixed = re.sub(r'(@-?(?:webkit-)?keyframes\s+\w+\s*\{)(\s*0\s*\{)', r'\1 0%{', content)
        if fixed != content:
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(fixed)
            print("    [fix] Patched bare 0 -> 0% in @keyframes CSS")

    def get_image_metadata(self):
        """Extracts coordinates of images/logos via PyMuPDF."""
        print(f"[*] Stage 1.5: Extracting image coordinates...")
        doc = fitz.open(self.input_pdf)
        images = []
        for page_num in range(len(doc)):
            page = doc[page_num]
            for img in page.get_images(full=True):
                rects = page.get_image_rects(img[0])
                for rect in rects:
                    images.append({
                        "page": page_num + 1,
                        "bbox": [rect.x0, rect.y0, rect.x1, rect.y1],
                        "width": rect.width,
                        "height": rect.height
                    })
        return images

# ==========================================
# 2. SEMANTIC ANALYZER (LlamaParse)
# ==========================================
class SemanticAnalyzer:
    def __init__(self, api_key):
        self.parser = LlamaParse(
            api_key=api_key,
            result_type="json",
            num_workers=4,
            verbose=True
        )

    def analyze(self, pdf_path):
        print(f"[*] Stage 2: Running LlamaParse for semantics...")
        return self.parser.get_json_result(pdf_path)

# ==========================================
# 3. GPT-4o MERGER (The Brain)
# ==========================================
class GPTMerger:
    def __init__(self, api_key):
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
        )

    @staticmethod
    def _extract_body(html):
        """Extract <body>...</body> content for a more useful prompt snippet."""
        m = re.search(r'<body[^>]*>(.*)</body>', html, re.DOTALL)
        return m.group(1).strip() if m else html

    @staticmethod
    def _strip_markdown_fences(text):
        """Remove ```html ... ``` fences that GPT sometimes wraps around output."""
        return re.sub(r'^```\w*\n?|```$', '', text.strip()).strip()

    def merge(self, html_content, semantic_json, image_data):
        print("[*] Stage 3: Merging visual and semantic layers via GPT-4o...")

        # Send the <body> content (the actual layout), not the huge CSS preamble
        body_content = self._extract_body(html_content)

        prompt = f"""
        You are a PDF-to-HTML restoration expert.

        INPUTS:
        1. HTML Layout: The <body> content from pdf2htmlEX (contains absolute positioning).
        2. Semantic Data: JSON from LlamaParse identifying tables and headers.
        3. Image BBoxes: Coordinate data for logos/images.

        TASK:
        - Maintain all original CSS coordinates (top, left) and classes from the HTML Layout.
        - Use the Semantic Data to convert fragmented <span> tags into semantic <table>, <h1>, and <p> tags.
        - Insert <img> tags using the Image BBoxes provided.
        - DO NOT change the visual positions. Only improve the internal structure and accessibility.
        - Return a complete, valid HTML document (with <!DOCTYPE html>, <head>, <body>).
        - Do NOT wrap your response in markdown code fences.

        LAYOUT BODY:
        {body_content[:8000]}

        SEMANTIC JSON:
        {json.dumps(semantic_json)[:3000]}

        IMAGE METADATA:
        {json.dumps(image_data)}

        Return only the corrected, valid HTML. No markdown fences.
        """

        response = self.client.chat.completions.create(
            model="openai/gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a specialized layout-preserving HTML developer. Return raw HTML only, never markdown code fences."},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )
        result = response.choices[0].message.content
        return self._strip_markdown_fences(result)

# ==========================================
# 4. ORCHESTRATION PIPELINE
# ==========================================
def run_full_restoration(pdf_path, openai_key, llama_key):
    # Clean output folder before each run
    if os.path.exists(_default_output_dir):
        shutil.rmtree(_default_output_dir)
        print(f"[*] Cleaned output folder: {_default_output_dir}")
    os.makedirs(_default_output_dir)

    # Initialize
    renderer = VisualRenderer(pdf_path)
    analyzer = SemanticAnalyzer(llama_key)
    merger = GPTMerger(openai_key)

    # Stage 1: pdf2htmlEX via Docker → layout.html
    layout_html_file = renderer.run_pdf2htmlex()

    # Stage 1.5: PyMuPDF image bbox extraction
    image_metadata = renderer.get_image_metadata()

    # Stage 2: LlamaParse semantic analysis
    semantic_data = analyzer.analyze(pdf_path)

    # Read layout.html (the final result)
    if layout_html_file and os.path.exists(layout_html_file):
        with open(layout_html_file, "r", encoding="utf-8") as f:
            raw_html = f.read()
    else:
        print("[-] Error: Layout HTML not found.")
        return

    # Stage 3: GPT merger (visual + semantic)
    refined_html = merger.merge(raw_html, semantic_data[0], image_metadata)

    print(f"\n[SUCCESS] Pipeline complete. Final result: {layout_html_file}")

# ==========================================
# MAIN ENTRY POINT
# ==========================================
if __name__ == "__main__":
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
    LLAMA_CLOUD_API_KEY = os.getenv("LLAMA_CLOUD_API_KEY", "")

    PDF_FILE = os.path.join(_tests_dir, "test_files", "test_pdf.pdf")

    if not OPENROUTER_API_KEY or not LLAMA_CLOUD_API_KEY:
        print("[-] Error: OPENROUTER_API_KEY and LLAMA_CLOUD_API_KEY must be set in .env.local")
    else:
        run_full_restoration(PDF_FILE, OPENROUTER_API_KEY, LLAMA_CLOUD_API_KEY)