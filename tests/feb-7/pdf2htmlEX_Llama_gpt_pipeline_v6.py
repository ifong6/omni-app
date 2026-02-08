"""
PDF-to-HTML pipeline v6
Phase 1 implementation with MULTI-ROUND LLM MERGE

Flow:
1. pdf2htmlEX -> layout.html (pixel perfect)
2. PyMuPDF -> image bboxes
3. LlamaParse -> semantic.json
4. MULTI-ROUND Claude merge -> final_restored.html
"""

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

_repo_root = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=_repo_root / ".env.local", override=True)

_tests_dir = os.path.dirname(os.path.abspath(__file__))
_default_output_dir = os.path.join(_tests_dir, "output_files", "pdf2htmlEX_Llama_gpt_pipeline_v6")

# =====================================================
# VISUAL RENDERER (pdf2htmlEX)
# =====================================================

class VisualRenderer:
    def __init__(self, input_pdf, output_dir=None):
        self.input_pdf = input_pdf
        self.output_dir = output_dir or _default_output_dir
        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)

    DOCKER_IMAGE = "pdf2htmlex/pdf2htmlex:0.18.8.rc2-master-20200820-ubuntu-20.04-x86_64"

    def run_pdf2htmlex(self):
        print("[*] Stage 1: Running pdf2htmlEX via Docker...")

        input_dir = os.path.dirname(os.path.abspath(self.input_pdf))
        input_filename = os.path.basename(self.input_pdf)
        output_filename = "layout.html"

        cmd = [
            "docker", "run", "--rm", "--platform", "linux/amd64",
            "-v", f"{input_dir}:/pdf_input",
            "-v", f"{os.path.abspath(self.output_dir)}:/pdf_output",
            self.DOCKER_IMAGE,
            "--zoom", "1.3",
            "--dest-dir", "/pdf_output",
            f"/pdf_input/{input_filename}",
            output_filename
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)
        output_path = os.path.join(self.output_dir, output_filename)

        if result.returncode != 0:
            print(f"[!] Docker command failed with code {result.returncode}")
            print(f"[!] stdout: {result.stdout}")
            print(f"[!] stderr: {result.stderr}")

        if os.path.exists(output_path):
            self._fix_css(output_path)
            print(f"[✓] Generated: {output_path}")
            return output_path
        else:
            print(f"[!] Output file not found: {output_path}")
            return None

    @staticmethod
    def _fix_css(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            content = f.read()
        fixed = re.sub(r'(@-?(?:webkit-)?keyframes\s+\w+\s*\{)(\s*0\s*\{)', r'\1 0%{', content)
        if fixed != content:
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(fixed)

    def get_image_metadata(self):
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

# =====================================================
# SEMANTIC ANALYZER (LlamaParse)
# =====================================================

class SemanticAnalyzer:
    def __init__(self, api_key):
        self.parser = LlamaParse(
            api_key=api_key,
            result_type="json",
            num_workers=4,
            verbose=True
        )

    def analyze(self, pdf_path):
        print(f"[*] Stage 2: Running LlamaParse...")
        return self.parser.get_json_result(pdf_path)

# =====================================================
# GPT MERGER WITH MULTI-ROUND STRATEGY
# =====================================================

class GPTMerger:
    def __init__(self, api_key):
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
        )

    @staticmethod
    def _extract_body(html):
        m = re.search(r'<body[^>]*>(.*)</body>', html, re.DOTALL)
        return m.group(1).strip() if m else html

    @staticmethod
    def _strip_markdown_fences(text):
        return re.sub(r'^```\\w*\\n?|```$', '', text.strip()).strip()

    def _get_system_prompt(self, round_num: int) -> str:
        if round_num == 1:
            return """You are a PDF-to-HTML restoration expert.
Structure the layout into proper semantic HTML while preserving ALL CSS positioning.
Do NOT change top/left coordinates."""

        if round_num == 2:
            return """You are an accessibility engineer.
Refine structure from human readability perspective:
- Fix tables split across divs
- Add missing thead
- Convert misgrouped spans into paragraphs
- Keep CSS positions intact."""

        return """You are an accessibility & SEO expert.
- Add aria-labels
- Improve semantic tags (ul/li)
- Reinforce image placement
- NEVER modify CSS coordinates."""

    def merge(self, html_content, semantic_json, image_data, round_num=1):
        print(f"[*] Merge round {round_num}")

        body_content = self._extract_body(html_content)

        prompt = f"""
INPUTS:
1. HTML body from pdf2htmlEX
2. Semantic JSON from LlamaParse
3. Image BBoxes

CONSTRAINTS:
- NEVER change CSS positions
- NEVER remove classes
- Return FULL valid HTML
- No markdown fences

HTML:
{body_content[:20000]}

SEMANTIC:
{json.dumps(semantic_json)[:4000]}

IMAGES:
{json.dumps(image_data)}

Return only HTML.
"""

        response = self.client.chat.completions.create(
            model="anthropic/claude-3-5-sonnet",
            messages=[
                {"role": "system", "content": self._get_system_prompt(round_num)},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )

        result = response.choices[0].message.content
        return self._strip_markdown_fences(result)

# =====================================================
# ORCHESTRATION WITH MULTI-PASS
# =====================================================
def run_full_restoration(pdf_path, openai_key, llama_key):
    if os.path.exists(_default_output_dir):
        shutil.rmtree(_default_output_dir)
    os.makedirs(_default_output_dir)

    renderer = VisualRenderer(pdf_path)
    analyzer = SemanticAnalyzer(llama_key)
    merger = GPTMerger(openai_key)

    layout_html_file = renderer.run_pdf2htmlex()

    if not layout_html_file or not os.path.exists(layout_html_file):
        print("[!] ERROR: Failed to generate layout.html from pdf2htmlEX")
        return

    image_metadata = renderer.get_image_metadata()
    semantic_data = analyzer.analyze(pdf_path)

    with open(layout_html_file, "r", encoding="utf-8") as f:
        full_html = f.read()

    # Extract <head> and <body> separately
    head_match = re.search(r"<head.*?>(.*?)</head>", full_html, re.DOTALL)
    body_match = re.search(r"<body.*?>(.*?)</body>", full_html, re.DOTALL)
    head_content = head_match.group(1).strip() if head_match else ""
    body_content = body_match.group(1).strip() if body_match else full_html

    refined_body = body_content

    # ======================
    # MULTI ROUND MERGE
    # ======================
    for round_num in range(1, 4):
        print(f"[*] Running merge round {round_num}")
        refined_body = merger.merge(
            refined_body,       # Only pass <body> content
            semantic_data[0],
            image_metadata,
            round_num
        )

        checkpoint_html = f"""<!DOCTYPE html>
<html>
<head>
{head_content}
</head>
<body>
{refined_body}
</body>
</html>
"""
        checkpoint_path = os.path.join(_default_output_dir, f"round_{round_num}.html")
        with open(checkpoint_path, "w", encoding="utf-8") as f:
            f.write(checkpoint_html)

    # Final full HTML
    final_path = os.path.join(_default_output_dir, "final_restored.html")
    with open(final_path, "w", encoding="utf-8") as f:
        f.write(checkpoint_html)

    print(f"[SUCCESS] Multi-round merge complete")
    print(f"[OUTPUT] Files saved to: {_default_output_dir}")
    print(f"[OUTPUT] Final HTML: {final_path}")


if __name__ == "__main__":
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
    LLAMA_CLOUD_API_KEY = os.getenv("LLAMA_CLOUD_API_KEY", "")

    PDF_FILE = os.path.join(_tests_dir, "test_files", "test_pdf.pdf")

    if not OPENROUTER_API_KEY or not LLAMA_CLOUD_API_KEY:
        print("Missing keys")
    else:
        run_full_restoration(PDF_FILE, OPENROUTER_API_KEY, LLAMA_CLOUD_API_KEY)
