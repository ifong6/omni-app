"""
PDF-to-HTML pipeline V2: LLM as CLASSIFIER, not GENERATOR.

Converts a PDF into pixel-perfect HTML via pdf2htmlEX (Docker), extracts
semantic structure (tables/headers) with LlamaParse, then uses an LLM to
CLASSIFY spans into semantic groups (plan.json). Python applies the plan
deterministically — zero risk of pixel drift.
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
from bs4 import BeautifulSoup
from dotenv import load_dotenv

# ── Load env ──────────────────────────────────────────────────────────────
_repo_root = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=_repo_root / ".env.local", override=True)

# ══════════════════════════════════════════════════════════════════════════
# PIPELINE FLOW (V2)
# ══════════════════════════════════════════════════════════════════════════
#
#  ┌─────────────────────────────────────────────────────────────────────┐
#  │  STAGE 1 — VisualRenderer.run_pdf2htmlex()                         │
#  │  ────────────────────────────────────────────────────────────────── │
#  │  INPUT:  test_files/test_pdf.pdf                                   │
#  │  HOW:    Docker runs pdf2htmlEX to convert PDF → pixel-perfect HTML│
#  │  OUTPUT: output_files/pdf2htmlEX_llama_pipeline/layout.html (TRUTH)│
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
#  │  STAGE 3 — SemanticPlanner.make_plan()                             │
#  │  ────────────────────────────────────────────────────────────────── │
#  │  INPUTS: layout.html (stripped) + LlamaParse JSON                  │
#  │  HOW:    LLM classifies spans into semantic groups                 │
#  │  OUTPUT: plan.json (classification, NOT generated HTML)            │
#  └─────────────────────────────────────────────────────────────────────┘
#                                    │
#                                    ▼
#  ┌─────────────────────────────────────────────────────────────────────┐
#  │  STAGE 4 — DOMTransformer.apply()                                  │
#  │  ────────────────────────────────────────────────────────────────── │
#  │  INPUTS: layout.html + plan.json                                   │
#  │  HOW:    Python applies semantic attributes deterministically      │
#  │  OUTPUT: final.html (layout UNTOUCHED, semantic attrs added)       │
#  └─────────────────────────────────────────────────────────────────────┘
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
        print("\n" + "=" * 70)
        print("  STAGE 1: pdf2htmlEX (Visual Renderer)")
        print("=" * 70)
        print(f"  INPUT PDF: {self.input_pdf}")
        print(f"  OUTPUT DIR: {self.output_dir}")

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
            print(f"  CMD: {' '.join(cmd)}")
            result = subprocess.run(cmd, check=True, capture_output=True, text=True)
            if result.stdout:
                print(f"  stdout: {result.stdout}")
            output_path = os.path.join(self.output_dir, output_filename)
            if os.path.exists(output_path):
                self._fix_css(output_path)
                # ── DEBUG: Inspect layout.html structure ──
                with open(output_path, "r", encoding="utf-8") as f:
                    html = f.read()
                soup = BeautifulSoup(html, 'html.parser')
                all_divs = soup.find_all('div')
                text_divs = soup.find_all('div', class_=lambda x: x and 't ' in x)
                pages = soup.find_all('div', id=lambda x: x and x.startswith('pf'))
                print(f"\n  [DEBUG] layout.html stats:")
                print(f"    File size:     {len(html):,} chars")
                print(f"    Total <div>s:  {len(all_divs)}")
                print(f"    Text divs (class='t ...'):  {len(text_divs)}")
                print(f"    Pages found:   {len(pages)}")
                if text_divs:
                    print(f"    First 5 text divs content:")
                    for i, div in enumerate(text_divs[:5]):
                        txt = div.get_text(strip=True)[:80]
                        classes = ' '.join(div.get('class', []))
                        print(f"      [{i}] class=\"{classes}\" → \"{txt}\"")
                    print(f"    Last 3 text divs content:")
                    for i, div in enumerate(text_divs[-3:], start=len(text_divs)-3):
                        txt = div.get_text(strip=True)[:80]
                        classes = ' '.join(div.get('class', []))
                        print(f"      [{i}] class=\"{classes}\" → \"{txt}\"")
                print("  " + "-" * 68)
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
        print("\n" + "=" * 70)
        print("  STAGE 2: LlamaParse (Semantic Analyzer)")
        print("=" * 70)
        print(f"  INPUT PDF: {pdf_path}")

        result = self.parser.get_json_result(pdf_path)

        # ── DEBUG: Inspect LlamaParse output ──
        print(f"\n  [DEBUG] LlamaParse result:")
        print(f"    Type: {type(result).__name__}, Length: {len(result) if result else 0}")
        if result:
            first = result[0] if isinstance(result, list) else result
            if isinstance(first, dict):
                print(f"    Top-level keys: {list(first.keys())}")
                pages = first.get("pages", [])
                print(f"    Pages: {len(pages)}")
                for i, page in enumerate(pages[:3]):
                    if isinstance(page, dict):
                        print(f"    Page {i} keys: {list(page.keys())}")
                        items = page.get("items", page.get("md", page.get("text", "")))
                        if isinstance(items, list):
                            print(f"    Page {i} items: {len(items)}")
                            for j, item in enumerate(items[:3]):
                                if isinstance(item, dict):
                                    print(f"      [{j}] type={item.get('type','?')} value=\"{str(item.get('value', item.get('text','')))[:60]}\"")
                                else:
                                    print(f"      [{j}] {str(item)[:80]}")
                        elif isinstance(items, str):
                            print(f"    Page {i} text preview: \"{items[:120]}...\"")
            # Save raw semantic data for inspection
            debug_path = os.path.join(os.path.dirname(pdf_path), "..", "output_files", "pdf2htmlEX_llama_pipeline", "semantic_raw.json")
            try:
                os.makedirs(os.path.dirname(debug_path), exist_ok=True)
                with open(debug_path, "w", encoding="utf-8") as f:
                    json.dump(result, f, indent=2, ensure_ascii=False, default=str)
                print(f"    Raw semantic JSON saved to: {debug_path}")
            except Exception as e:
                print(f"    [!] Could not save raw semantic JSON: {e}")
        else:
            print("    [!] LlamaParse returned empty/None!")
        print("  " + "-" * 68)
        return result


# ==========================================
# 3. SEMANTIC PLANNER (LLM as Classifier)
# ==========================================
class SemanticPlanner:
    """
    LLM outputs a PLAN mapping span IDs to semantic roles.
    NO HTML generation!
    """
    def __init__(self, api_key):
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
        )
        self.model = "anthropic/claude-sonnet-4.5"

    def make_plan(self, html_content, semantic_json):
        """
        Returns JSON plan like:
        {
          "headers": [0, 1, 2],
          "tables": [
            {"id": "table1", "header_rows": [[10, 11]], "data_rows": [[12, 13]]}
          ],
          "key_value_pairs": [
            {"key_id": 20, "value_id": 21}
          ],
          "lists": [
            {"id": "list1", "items": [30, 31, 32]}
          ]
        }
        """
        print("\n" + "=" * 70)
        print("  STAGE 3: SemanticPlanner (LLM as Classifier)")
        print("=" * 70)
        print(f"  Model: {self.model}")

        # Extract body and strip base64
        body = self._extract_body(html_content)
        body_stripped = self._strip_base64(body)

        # Extract span IDs for reference
        span_ids = self._extract_span_ids(body_stripped)

        print(f"\n  [DEBUG] Input preparation:")
        print(f"    Full HTML size:           {len(html_content):,} chars")
        print(f"    Body extracted size:      {len(body):,} chars")
        print(f"    Body after base64 strip:  {len(body_stripped):,} chars")
        print(f"    Total text spans found:   {len(span_ids)}")
        print(f"    Span IDs (first 10):      {span_ids[:10]}")
        print(f"    Body sent to LLM:         {min(len(body_stripped), 8000):,} chars (capped at 8000)")
        print(f"    Semantic JSON sent:       {min(len(json.dumps(semantic_json, ensure_ascii=False)), 4000):,} chars (capped at 4000)")

        # ── DEBUG: Show what the LLM actually sees ──
        print(f"\n  [DEBUG] Body preview (first 500 chars sent to LLM):")
        preview = body_stripped[:500].replace('\n', '\n    ')
        print(f"    {preview}")

        print(f"\n  [DEBUG] Semantic JSON preview (first 500 chars):")
        sem_preview = json.dumps(semantic_json, ensure_ascii=False)[:500]
        print(f"    {sem_preview}")

        prompt = f"""You are a SPAN CLASSIFIER.

Your ONLY job is to identify which spans belong to which semantic groups.

INPUT:
1. HTML with absolutely positioned spans (pdf2htmlEX output)
2. Semantic JSON from LlamaParse

OUTPUT FORMAT (JSON only):
{{
  "headers": ["<span_id>", ...],
  "tables": [
    {{
      "id": "table1",
      "header_rows": [["<span_id>", "<span_id>"]],
      "data_rows": [["<span_id>", "<span_id>"]]
    }}
  ],
  "key_value_pairs": [
    {{"key_id": "<span_id>", "value_id": "<span_id>"}}
  ],
  "lists": [
    {{"id": "list1", "items": ["<span_id>", "<span_id>"]}}
  ]
}}

RULES:
1. You MUST use actual span IDs from the HTML (look for class="t m0 x...")
2. Analyze geometric alignment (x, y coordinates) to group related spans
3. Use semantic JSON to understand what each group represents
4. Return ONLY valid JSON, no markdown fences

Available span IDs: {json.dumps(span_ids[:50])}...
Total spans: {len(span_ids)}

HTML BODY (first 8000 chars):
{body_stripped[:8000]}

SEMANTIC JSON:
{json.dumps(semantic_json, ensure_ascii=False)[:4000]}

Return your classification plan as JSON:
"""

        print(f"\n  [DEBUG] Total prompt size: {len(prompt):,} chars")
        print(f"  Sending to {self.model}...")

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a span classifier. Output ONLY valid JSON. No markdown fences."
                },
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )

        result = response.choices[0].message.content.strip()

        # ── DEBUG: Show raw LLM response ──
        print(f"\n  [DEBUG] LLM raw response ({len(result)} chars):")
        print(f"    {result[:800]}")
        if len(result) > 800:
            print(f"    ... ({len(result) - 800} more chars)")

        # ── DEBUG: Token usage if available ──
        usage = getattr(response, 'usage', None)
        if usage:
            print(f"\n  [DEBUG] Token usage:")
            print(f"    Prompt tokens:     {getattr(usage, 'prompt_tokens', '?')}")
            print(f"    Completion tokens: {getattr(usage, 'completion_tokens', '?')}")
            print(f"    Total tokens:      {getattr(usage, 'total_tokens', '?')}")

        # Strip markdown fences if present
        result = re.sub(r'^```json\s*|\s*```$', '', result, flags=re.MULTILINE)

        try:
            plan = json.loads(result)
            # ── DEBUG: Plan quality summary ──
            print(f"\n  [DEBUG] Plan parsed successfully:")
            print(f"    Headers:         {len(plan.get('headers', []))} spans")
            print(f"    Tables:          {len(plan.get('tables', []))} tables")
            for t in plan.get('tables', []):
                h_cells = sum(len(r) for r in t.get('header_rows', []))
                d_cells = sum(len(r) for r in t.get('data_rows', []))
                print(f"      {t.get('id','?')}: {len(t.get('header_rows',[]))} header rows ({h_cells} cells), {len(t.get('data_rows',[]))} data rows ({d_cells} cells)")
            print(f"    Key-value pairs: {len(plan.get('key_value_pairs', []))} pairs")
            print(f"    Lists:           {len(plan.get('lists', []))} lists")
            for lst in plan.get('lists', []):
                print(f"      {lst.get('id','?')}: {len(lst.get('items',[]))} items")
            total_classified = (
                len(plan.get('headers', []))
                + sum(sum(len(r) for r in t.get('header_rows', [])) + sum(len(r) for r in t.get('data_rows', [])) for t in plan.get('tables', []))
                + len(plan.get('key_value_pairs', [])) * 2
                + sum(len(lst.get('items', [])) for lst in plan.get('lists', []))
            )
            coverage = (total_classified / len(span_ids) * 100) if span_ids else 0
            print(f"    Total span refs:  {total_classified} / {len(span_ids)} ({coverage:.1f}% coverage)")
            if coverage < 20:
                print(f"    [!] WARNING: Very low coverage — LLM may not be matching spans correctly")
            print("  " + "-" * 68)
            return plan
        except json.JSONDecodeError as e:
            print(f"\n  [!] FAILED to parse LLM response as JSON: {e}")
            print(f"  Response was: {result[:500]}...")
            print("  " + "-" * 68)
            return {}

    @staticmethod
    def _extract_body(html):
        m = re.search(r'<body[^>]*>(.*)</body>', html, re.DOTALL)
        return m.group(1) if m else html

    @staticmethod
    def _strip_base64(html):
        return re.sub(r'src="data:image/[^"]+"', 'src="[IMG]"', html)

    @staticmethod
    def _extract_span_ids(html):
        """Extract all div.t IDs for reference"""
        soup = BeautifulSoup(html, 'html.parser')
        divs = soup.find_all('div', class_=lambda x: x and 't ' in x)

        ids = []
        for i, _ in enumerate(divs):
            ids.append(f"span_{i}")
        return ids


# ==========================================
# 4. DOM TRANSFORMER (Deterministic Apply)
# ==========================================
class DOMTransformer:
    """
    Applies the semantic plan to the HTML.
    100% deterministic. Zero pixel drift.
    """
    @staticmethod
    def _parse_idx(value):
        """Parse span index from int (5) or string ('span_5') format."""
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            m = re.search(r'(\d+)$', value)
            return int(m.group(1)) if m else None
        return None

    def apply(self, html, plan):
        print("\n" + "=" * 70)
        print("  STAGE 4: DOMTransformer (Deterministic Apply)")
        print("=" * 70)

        soup = BeautifulSoup(html, 'html.parser')

        # Get all text divs
        text_divs = soup.find_all('div', class_=lambda x: x and 't ' in x)
        n = len(text_divs)

        print(f"  [DEBUG] Total text divs in DOM: {n}")
        if not plan:
            print(f"  [!] WARNING: Plan is empty — nothing to apply!")
            return str(soup)

        applied = {"headers": 0, "table_headers": 0, "table_cells": 0,
                    "keys": 0, "values": 0, "list_items": 0}
        skipped = {"out_of_range": 0, "parse_failed": 0}

        # 1. Mark headers
        for raw_idx in plan.get("headers", []):
            idx = self._parse_idx(raw_idx)
            if idx is None:
                skipped["parse_failed"] += 1
                print(f"    [SKIP] Could not parse header idx: {raw_idx!r}")
                continue
            if idx >= n:
                skipped["out_of_range"] += 1
                print(f"    [SKIP] Header idx {idx} out of range (max {n-1})")
                continue
            text_divs[idx]['data-semantic'] = 'header'
            text_divs[idx]['role'] = 'heading'
            applied["headers"] += 1
            txt = text_divs[idx].get_text(strip=True)[:60]
            print(f"    [APPLY] Header: span_{idx} → \"{txt}\"")

        # 2. Mark tables
        for table in plan.get("tables", []):
            table_id = table.get("id", "unknown")
            print(f"\n    [TABLE] {table_id}:")

            # Mark header rows
            for row_i, row in enumerate(table.get("header_rows", [])):
                for raw_idx in row:
                    idx = self._parse_idx(raw_idx)
                    if idx is None:
                        skipped["parse_failed"] += 1
                        continue
                    if idx >= n:
                        skipped["out_of_range"] += 1
                        print(f"      [SKIP] Table header idx {idx} out of range")
                        continue
                    text_divs[idx]['data-semantic'] = f'table-{table_id}-header'
                    text_divs[idx]['role'] = 'columnheader'
                    applied["table_headers"] += 1
                    txt = text_divs[idx].get_text(strip=True)[:40]
                    print(f"      [APPLY] Header row {row_i}: span_{idx} → \"{txt}\"")

            # Mark data rows
            for row_i, row in enumerate(table.get("data_rows", [])):
                for raw_idx in row:
                    idx = self._parse_idx(raw_idx)
                    if idx is None:
                        skipped["parse_failed"] += 1
                        continue
                    if idx >= n:
                        skipped["out_of_range"] += 1
                        print(f"      [SKIP] Table cell idx {idx} out of range")
                        continue
                    text_divs[idx]['data-semantic'] = f'table-{table_id}-cell'
                    text_divs[idx]['role'] = 'cell'
                    applied["table_cells"] += 1
                    txt = text_divs[idx].get_text(strip=True)[:40]
                    print(f"      [APPLY] Data row {row_i}: span_{idx} → \"{txt}\"")

        # 3. Mark key-value pairs
        if plan.get("key_value_pairs"):
            print(f"\n    [KEY-VALUE PAIRS]:")
        for kv in plan.get("key_value_pairs", []):
            key_idx = self._parse_idx(kv.get("key_id"))
            value_idx = self._parse_idx(kv.get("value_id"))

            if key_idx is not None and key_idx < n:
                text_divs[key_idx]['data-semantic'] = 'key'
                applied["keys"] += 1
                ktxt = text_divs[key_idx].get_text(strip=True)[:40]
            elif key_idx is not None:
                skipped["out_of_range"] += 1
                ktxt = f"(idx {key_idx} OOR)"
            else:
                skipped["parse_failed"] += 1
                ktxt = "(parse fail)"

            if value_idx is not None and value_idx < n:
                text_divs[value_idx]['data-semantic'] = 'value'
                applied["values"] += 1
                vtxt = text_divs[value_idx].get_text(strip=True)[:40]
            elif value_idx is not None:
                skipped["out_of_range"] += 1
                vtxt = f"(idx {value_idx} OOR)"
            else:
                skipped["parse_failed"] += 1
                vtxt = "(parse fail)"

            print(f"      [APPLY] key={ktxt} → value={vtxt}")

        # 4. Mark lists
        for lst in plan.get("lists", []):
            list_id = lst.get("id", "unknown")
            items = lst.get("items", [])
            print(f"\n    [LIST] {list_id} ({len(items)} items):")
            for raw_idx in items:
                idx = self._parse_idx(raw_idx)
                if idx is None:
                    skipped["parse_failed"] += 1
                    continue
                if idx >= n:
                    skipped["out_of_range"] += 1
                    print(f"      [SKIP] List item idx {idx} out of range")
                    continue
                text_divs[idx]['data-semantic'] = f'list-{list_id}-item'
                applied["list_items"] += 1
                txt = text_divs[idx].get_text(strip=True)[:60]
                print(f"      [APPLY] span_{idx} → \"{txt}\"")

        # ── DEBUG: Summary ──
        total_applied = sum(applied.values())
        total_skipped = sum(skipped.values())
        result_html = str(soup)

        print(f"\n  {'=' * 50}")
        print(f"  STAGE 4 SUMMARY")
        print(f"  {'=' * 50}")
        print(f"    Total spans in DOM:    {n}")
        print(f"    Applied successfully:  {total_applied}")
        for k, v in applied.items():
            if v > 0:
                print(f"      {k}: {v}")
        print(f"    Skipped:               {total_skipped}")
        if skipped["out_of_range"]:
            print(f"      out_of_range: {skipped['out_of_range']}")
        if skipped["parse_failed"]:
            print(f"      parse_failed: {skipped['parse_failed']}")
        coverage = (total_applied / n * 100) if n else 0
        print(f"    DOM coverage:          {total_applied}/{n} ({coverage:.1f}%)")
        print(f"    Output HTML size:      {len(result_html):,} chars")
        size_diff = len(result_html) - len(html)
        print(f"    Size delta:            {'+' if size_diff >= 0 else ''}{size_diff:,} chars (attrs added)")
        if total_applied == 0:
            print(f"\n  [!] CRITICAL: Zero spans were modified!")
            print(f"      The final.html is IDENTICAL to layout.html")
            print(f"      Possible causes:")
            print(f"        - Plan is empty or malformed")
            print(f"        - Span IDs in plan don't match DOM indices")
            print(f"        - All indices out of range")
        print("  " + "-" * 68)

        return result_html


# ==========================================
# 5. ORCHESTRATION PIPELINE (V2)
# ==========================================
def run_full_restoration(pdf_path, openai_key, llama_key):
    """
    V2 Pipeline:
    1. pdf2htmlEX  -> layout.html   (pixel-perfect, UNCHANGED)
    2. LlamaParse  -> semantic.json (UNCHANGED)
    3. LLM         -> plan.json     (classifier only, NOT generator)
    4. Python      -> final.html    (deterministic DOM transform)
    """
    # Clean output folder before each run
    if os.path.exists(_default_output_dir):
        shutil.rmtree(_default_output_dir)
        print(f"[*] Cleaned output folder: {_default_output_dir}")
    os.makedirs(_default_output_dir)

    # Stage 1: pdf2htmlEX via Docker -> layout.html
    renderer = VisualRenderer(pdf_path)
    layout_html_file = renderer.run_pdf2htmlex()

    if not layout_html_file or not os.path.exists(layout_html_file):
        print("[-] Error: Layout HTML not found.")
        return

    # Stage 2: LlamaParse semantic analysis
    analyzer = SemanticAnalyzer(llama_key)
    semantic_data = analyzer.analyze(pdf_path)

    # Read layout.html (baseline visual truth)
    with open(layout_html_file, "r", encoding="utf-8") as f:
        raw_html = f.read()

    # Stage 3: LLM makes classification plan
    planner = SemanticPlanner(openai_key)
    print("[*] Stage 3: LLM generating semantic plan...")
    plan = planner.make_plan(raw_html, semantic_data[0] if semantic_data else {})

    # Save plan for inspection
    plan_path = os.path.join(_default_output_dir, "semantic_plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)
    print(f"    Plan saved to: {plan_path}")

    # Stage 4: Apply plan deterministically
    transformer = DOMTransformer()
    print("[*] Stage 4: Applying semantic plan...")
    final_html = transformer.apply(raw_html, plan)

    # Save final output
    final_path = os.path.join(_default_output_dir, "final.html")
    with open(final_path, "w", encoding="utf-8") as f:
        f.write(final_html)

    # ── DEBUG: Final diff summary ──
    with open(final_path, "r", encoding="utf-8") as f:
        final_content = f.read()

    print("\n" + "=" * 70)
    print("  PIPELINE COMPLETE — FINAL SUMMARY")
    print("=" * 70)
    print(f"    Layout (unchanged): {layout_html_file}")
    print(f"    Semantic plan:      {plan_path}")
    print(f"    Final output:       {final_path}")
    print(f"\n    layout.html size:   {len(raw_html):,} chars")
    print(f"    final.html size:    {len(final_content):,} chars")
    print(f"    Difference:         {len(final_content) - len(raw_html):+,} chars")

    # Count semantic attrs added
    data_sem_count = final_content.count('data-semantic=')
    role_count = final_content.count('role=')
    print(f"    data-semantic attrs: {data_sem_count}")
    print(f"    role attrs:          {role_count}")

    if data_sem_count == 0 and role_count == 0:
        print(f"\n    [!] CRITICAL: No semantic attributes were added!")
        print(f"        final.html == layout.html (no improvement)")
    elif raw_html == final_content:
        print(f"\n    [!] CRITICAL: Files are byte-identical — nothing changed!")
    else:
        print(f"\n    [OK] Semantic enrichment applied.")
    print("=" * 70)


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
