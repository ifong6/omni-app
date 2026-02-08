"""
PDF-to-HTML Pipeline V5: Layout Intelligence

New component: LayoutIntelligence
- Uses LLM to analyze CSS positioning like a visual designer
- Detects misalignments and fixes them
- Preserves pixel-perfect layout while correcting obvious errors
"""

import os
import re
import json
from pathlib import Path
from openai import OpenAI
from llama_parse import LlamaParse
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from collections import defaultdict

_repo_root = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=_repo_root / ".env.local", override=True)


class LayoutIntelligence:
    """
    Acts as a visual designer - analyzes CSS and fixes misalignments.
    """
    
    def __init__(self, api_key):
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
        )
        self.model = "anthropic/claude-sonnet-4.5"
    
    def analyze_and_fix(self, html):
        """Main entry point - analyze layout and fix CSS"""
        print("\n[LAYOUT INTELLIGENCE] Analyzing CSS positioning...")
        
        # 1. Extract CSS
        css_text = self._extract_css(html)
        x_classes = self._parse_x_classes(css_text)
        
        print(f"  Found {len(x_classes)} x-position classes")
        
        # 2. Group divs by y-position
        soup = BeautifulSoup(html, 'html.parser')
        text_divs = soup.find_all('div', class_=lambda x: x and 't ' in x)
        
        div_groups = self._group_by_y(text_divs)
        print(f"  Grouped into {len(div_groups)} vertical sections")
        
        # 3. Ask LLM to analyze
        analysis = self._ask_llm_to_analyze(x_classes, div_groups)
        
        # 4. Apply fixes
        if analysis and analysis.get("alignments"):
            print(f"  LLM detected {len(analysis['alignments'])} alignment issues")
            fixed_html = self._apply_css_fixes(html, css_text, analysis)
            return fixed_html
        else:
            print("  No alignment issues detected")
            return html
    
    def _extract_css(self, html):
        """Extract the CSS block containing x-position classes (not the base CSS)."""
        blocks = re.findall(r'<style[^>]*>(.*?)</style>', html, re.DOTALL)
        # Return the block that has .x* left-position rules
        for block in blocks:
            if re.search(r'\.x[0-9a-f]+\s*\{', block, re.IGNORECASE):
                return block
        # Fallback: return all blocks concatenated
        return '\n'.join(blocks)
    
    def _parse_x_classes(self, css):
        """Parse all .x* classes and their left values"""
        x_classes = {}
        pattern = r'\.x([0-9a-f]+)\s*\{\s*left:\s*([\d.]+)px'
        
        for match in re.finditer(pattern, css, re.IGNORECASE):
            class_name = f".x{match.group(1)}"
            left_value = float(match.group(2))
            x_classes[class_name] = left_value
        
        return x_classes
    
    def _group_by_y(self, text_divs):
        """Group divs by y-position"""
        groups = defaultdict(list)
        
        for div in text_divs:
            classes = div.get('class', [])
            y_class = next((c for c in classes if c.startswith('y')), None)
            
            if y_class:
                x_class = next((c for c in classes if c.startswith('x')), None)
                text = div.get_text(strip=True)
                
                groups[y_class].append({
                    'x_class': f'.{x_class}' if x_class else None,
                    'text': text[:80]  # Truncate for LLM
                })
        
        return dict(groups)
    
    def _ask_llm_to_analyze(self, x_classes, div_groups):
        """Ask LLM to detect misalignments"""
        
        # Prepare summary for LLM
        summary = []
        for y_class, divs in list(div_groups.items())[:20]:  # Limit to first 20 groups
            summary.append({
                'y_class': y_class,
                'divs': divs
            })
        
        prompt = f"""You are a visual designer analyzing HTML layout for misalignments.

CSS X-POSITION CLASSES:
{json.dumps(x_classes, indent=2)}

DIVS GROUPED BY Y-POSITION (vertical groups):
{json.dumps(summary, indent=2, ensure_ascii=False)}

TASK:
Detect text that should be left-aligned but has different x-positions.

COMMON PATTERNS:
1. Contact info (company, address, phone, fax) should align
2. Key-value pairs should align their keys
3. Form fields should align their labels
4. List items should align

RULES:
- If divs in adjacent y-groups have related content (company info, contact details), they should align
- Phone/fax numbers should align with company name
- Addresses should align with company name
- Don't fix intentional indentation (like nested lists)

OUTPUT FORMAT (JSON only, no markdown):
{{
  "alignments": [
    {{
      "affected_x_classes": [".x4", ".x5"],
      "current_positions": [200.0, 205.0],
      "should_align_to": 150.0,
      "reason": "Contact information should align with company name"
    }}
  ]
}}

If no misalignments detected, return: {{"alignments": []}}

Analyze and return JSON:
"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a visual designer. Output ONLY valid JSON. No markdown fences."
                    },
                    {"role": "user", "content": prompt}
                ],
                temperature=0
            )
            
            result = response.choices[0].message.content.strip()
            result = re.sub(r'^```json\s*|\s*```$', '', result, flags=re.MULTILINE)
            
            analysis = json.loads(result)
            
            # Log analysis
            if analysis.get("alignments"):
                print("\n  [LLM ANALYSIS]:")
                for fix in analysis["alignments"]:
                    print(f"    - {fix.get('reason', 'Unknown reason')}")
                    print(f"      Align {fix.get('affected_x_classes', [])} to {fix.get('should_align_to')}px")
            
            return analysis
            
        except Exception as e:
            print(f"  [!] LLM analysis failed: {e}")
            return {"alignments": []}
    
    def _apply_css_fixes(self, html, original_css, analysis):
        """Apply CSS fixes based on LLM analysis"""
        
        modified_css = original_css
        
        for fix in analysis.get("alignments", []):
            affected_classes = fix.get("affected_x_classes", [])
            new_position = fix.get("should_align_to")
            
            if not affected_classes or new_position is None:
                continue
            
            for class_name in affected_classes:
                # Remove leading dot for regex
                class_id = class_name.lstrip('.')
                
                # Find and replace the left value
                pattern = rf'(\.{class_id}\s*\{{\s*left:\s*)[\d.]+px'
                replacement = rf'\g<1>{new_position}px'
                
                modified_css = re.sub(pattern, replacement, modified_css)
                print(f"  ✓ Fixed {class_name}: left → {new_position}px")
        
        # Replace only the style block that contains x-position classes
        def _replace_x_block(match):
            block_css = match.group(2)
            if re.search(r'\.x[0-9a-f]+\s*\{', block_css, re.IGNORECASE):
                return match.group(1) + modified_css + match.group(3)
            return match.group(0)  # Leave other style blocks untouched

        html = re.sub(
            r'(<style[^>]*>)(.*?)(</style>)',
            _replace_x_block,
            html,
            flags=re.DOTALL
        )

        return html


# Reuse existing components
class VisualRenderer:
    def __init__(self, input_pdf, output_dir):
        self.input_pdf = input_pdf
        self.output_dir = output_dir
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
        
        result = os.system(' '.join(cmd))
        output_path = os.path.join(self.output_dir, output_filename)
        
        if os.path.exists(output_path):
            self._fix_css(output_path)
            return output_path
        return None
    
    @staticmethod
    def _fix_css(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            content = f.read()
        fixed = re.sub(r'(@-?(?:webkit-)?keyframes\s+\w+\s*\{)(\s*0\s*\{)', r'\1 0%{', content)
        if fixed != content:
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(fixed)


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


class SemanticPlanner:
    def __init__(self, api_key):
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1",
        )
        self.model = "anthropic/claude-sonnet-4.5"

    def make_plan(self, html_content, semantic_json):
        body = self._extract_body(html_content)
        body = self._strip_base64(body)
        span_ids = self._extract_span_ids(body)
        
        prompt = f"""You are a SPAN CLASSIFIER.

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
  ]
}}

Available span IDs: {json.dumps(span_ids[:50])}...
Total spans: {len(span_ids)}

HTML BODY (first 8000 chars):
{body[:8000]}

SEMANTIC JSON:
{json.dumps(semantic_json, ensure_ascii=False)[:4000]}

Return JSON only:
"""

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "Output ONLY valid JSON."},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )
        
        result = response.choices[0].message.content.strip()
        result = re.sub(r'^```json\s*|\s*```$', '', result, flags=re.MULTILINE)
        
        try:
            return json.loads(result)
        except:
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
        soup = BeautifulSoup(html, 'html.parser')
        divs = soup.find_all('div', class_=lambda x: x and 't ' in x)
        return [f"span_{i}" for i in range(len(divs))]


class DOMTransformer:
    def apply(self, html, plan):
        soup = BeautifulSoup(html, 'html.parser')
        text_divs = soup.find_all('div', class_=lambda x: x and 't ' in x)
        
        # Mark headers
        for idx_str in plan.get("headers", []):
            idx = int(idx_str.replace("span_", ""))
            if idx < len(text_divs):
                text_divs[idx]['data-semantic'] = 'header'
                text_divs[idx]['role'] = 'heading'
        
        # Mark tables
        for table in plan.get("tables", []):
            for row in table.get("header_rows", []):
                for idx_str in row:
                    idx = int(idx_str.replace("span_", ""))
                    if idx < len(text_divs):
                        text_divs[idx]['data-semantic'] = 'table-header'
                        text_divs[idx]['role'] = 'columnheader'
            
            for row in table.get("data_rows", []):
                for idx_str in row:
                    idx = int(idx_str.replace("span_", ""))
                    if idx < len(text_divs):
                        text_divs[idx]['data-semantic'] = 'table-cell'
                        text_divs[idx]['role'] = 'cell'
        
        # Mark key-values
        for kv in plan.get("key_value_pairs", []):
            key_idx = int(kv.get("key_id", "span_0").replace("span_", ""))
            val_idx = int(kv.get("value_id", "span_0").replace("span_", ""))
            
            if key_idx < len(text_divs):
                text_divs[key_idx]['data-semantic'] = 'key'
            if val_idx < len(text_divs):
                text_divs[val_idx]['data-semantic'] = 'value'
        
        return str(soup)


def run_v5_pipeline(pdf_path, openai_key, llama_key):
    """V5: Layout Intelligence + Semantic Enrichment"""
    output_dir = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "output_files", "pdf2htmlEX_Llama_gpt_pipeline_v5"
    )
    
    if os.path.exists(output_dir):
        import shutil
        shutil.rmtree(output_dir)
    os.makedirs(output_dir)
    
    # ──────────────────────────────────────────────────────────────────
    # STAGE 1: pdf2htmlEX → layout.html (TRUTH)
    # ──────────────────────────────────────────────────────────────────
    renderer = VisualRenderer(pdf_path, output_dir)
    layout_html_file = renderer.run_pdf2htmlex()

    if not layout_html_file or not os.path.exists(layout_html_file):
        print("[-] Error: Layout HTML not found.")
        return

    with open(layout_html_file, "r", encoding="utf-8") as f:
        raw_html = f.read()

    # ── STAGE 1 RESULT ──
    soup1 = BeautifulSoup(raw_html, "html.parser")
    text_divs_1 = soup1.find_all("div", class_=lambda x: x and "t " in x)
    pages_1 = soup1.find_all("div", id=lambda x: x and x.startswith("pf"))
    print("\n" + "=" * 70)
    print("  STAGE 1 RESULT: pdf2htmlEX → layout.html (TRUTH)")
    print("=" * 70)
    print(f"    Output file:     {layout_html_file}")
    print(f"    File size:       {len(raw_html):,} chars")
    print(f"    Pages:           {len(pages_1)}")
    print(f"    Text spans:      {len(text_divs_1)}")
    print(f"    Images (<img>):  {len(soup1.find_all('img'))}")
    print("-" * 70)

    # ──────────────────────────────────────────────────────────────────
    # STAGE 2: LayoutIntelligence → layout_corrected.html
    # ──────────────────────────────────────────────────────────────────
    layout_ai = LayoutIntelligence(openai_key)
    corrected_html = layout_ai.analyze_and_fix(raw_html)

    corrected_path = os.path.join(output_dir, "layout_corrected.html")
    with open(corrected_path, "w", encoding="utf-8") as f:
        f.write(corrected_html)

    # ── STAGE 2 RESULT ──
    css_changed = raw_html != corrected_html
    size_diff_2 = len(corrected_html) - len(raw_html)
    # Verify x-classes survived
    x_count_orig = len(re.findall(r'\.x[0-9a-f]+\{left:', raw_html, re.IGNORECASE))
    x_count_corr = len(re.findall(r'\.x[0-9a-f]+\{left:', corrected_html, re.IGNORECASE))
    style_count_orig = len(re.findall(r'<style', raw_html))
    style_count_corr = len(re.findall(r'<style', corrected_html))
    print("\n" + "=" * 70)
    print("  STAGE 2 RESULT: LayoutIntelligence → layout_corrected.html")
    print("=" * 70)
    print(f"    Output file:       {corrected_path}")
    print(f"    CSS modified:      {'YES' if css_changed else 'NO (no fixes needed)'}")
    print(f"    Size delta:        {'+' if size_diff_2 >= 0 else ''}{size_diff_2:,} chars")
    print(f"    <style> blocks:    {style_count_orig} → {style_count_corr}")
    print(f"    x-position classes: {x_count_orig} → {x_count_corr}")
    if x_count_corr == 0 and x_count_orig > 0:
        print(f"    [!] CRITICAL: x-position classes were destroyed!")
    if style_count_corr != style_count_orig:
        print(f"    [!] WARNING: <style> block count changed!")
    print("-" * 70)

    # ──────────────────────────────────────────────────────────────────
    # STAGE 3: LlamaParse → semantic.json
    # ──────────────────────────────────────────────────────────────────
    analyzer = SemanticAnalyzer(llama_key)
    semantic_data = analyzer.analyze(pdf_path)

    # ── STAGE 3 RESULT ──
    sem_entry = semantic_data[0] if semantic_data else {}
    sem_pages = sem_entry.get("pages", []) if isinstance(sem_entry, dict) else []
    print("\n" + "=" * 70)
    print("  STAGE 3 RESULT: LlamaParse → semantic.json")
    print("=" * 70)
    print(f"    Result type:     {type(semantic_data).__name__}")
    print(f"    Top-level items: {len(semantic_data) if semantic_data else 0}")
    print(f"    Pages parsed:    {len(sem_pages)}")
    if isinstance(sem_entry, dict):
        print(f"    Top-level keys:  {list(sem_entry.keys())}")

    sem_path = os.path.join(output_dir, "semantic_raw.json")
    with open(sem_path, "w", encoding="utf-8") as f:
        json.dump(semantic_data, f, indent=2, ensure_ascii=False, default=str)
    print(f"    Saved to:        {sem_path}")
    print("-" * 70)

    # ──────────────────────────────────────────────────────────────────
    # STAGE 4: LLM → plan.json (CLASSIFICATION)
    # ──────────────────────────────────────────────────────────────────
    planner = SemanticPlanner(openai_key)
    plan = planner.make_plan(corrected_html, sem_entry)

    plan_path = os.path.join(output_dir, "semantic_plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)

    # ── STAGE 4 RESULT ──
    n_headers = len(plan.get("headers", []))
    n_tables = len(plan.get("tables", []))
    n_kv = len(plan.get("key_value_pairs", []))
    total_span_refs = (
        n_headers
        + sum(
            sum(len(r) for r in t.get("header_rows", []))
            + sum(len(r) for r in t.get("data_rows", []))
            for t in plan.get("tables", [])
        )
        + n_kv * 2
    )
    coverage = (total_span_refs / len(text_divs_1) * 100) if text_divs_1 else 0

    print("\n" + "=" * 70)
    print("  STAGE 4 RESULT: LLM → plan.json (CLASSIFICATION)")
    print("=" * 70)
    print(f"    Model:           {planner.model}")
    print(f"    Saved to:        {plan_path}")
    print(f"    Headers:         {n_headers} spans")
    print(f"    Tables:          {n_tables}")
    for t in plan.get("tables", []):
        hr = sum(len(r) for r in t.get("header_rows", []))
        dr = sum(len(r) for r in t.get("data_rows", []))
        print(f"      {t.get('id', '?')}: {len(t.get('header_rows', []))} hdr rows ({hr} cells), {len(t.get('data_rows', []))} data rows ({dr} cells)")
    print(f"    Key-value pairs: {n_kv}")
    print(f"    Total span refs: {total_span_refs} / {len(text_divs_1)} ({coverage:.1f}% coverage)")
    print("-" * 70)

    # ──────────────────────────────────────────────────────────────────
    # STAGE 5: DOMTransformer → final.html (SEMANTIC ENRICHMENT)
    # ──────────────────────────────────────────────────────────────────
    transformer = DOMTransformer()
    final_html = transformer.apply(corrected_html, plan)

    final_path = os.path.join(output_dir, "final.html")
    with open(final_path, "w", encoding="utf-8") as f:
        f.write(final_html)

    # ── STAGE 5 RESULT ──
    data_sem_count = final_html.count("data-semantic=")
    role_count = final_html.count("role=")
    size_diff_5 = len(final_html) - len(corrected_html)
    x_count_final = len(re.findall(r'\.x[0-9a-f]+\{left:', final_html, re.IGNORECASE))

    print("\n" + "=" * 70)
    print("  STAGE 5 RESULT: DOMTransformer → final.html")
    print("=" * 70)
    print(f"    Output file:          {final_path}")
    print(f"    corrected.html size:  {len(corrected_html):,} chars")
    print(f"    final.html size:      {len(final_html):,} chars")
    print(f"    Size delta:           {'+' if size_diff_5 >= 0 else ''}{size_diff_5:,} chars")
    print(f"    data-semantic attrs:  {data_sem_count}")
    print(f"    role attrs added:     {role_count}")
    print(f"    x-position classes:   {x_count_final} (should match {x_count_orig})")
    print("-" * 70)

    # ──────────────────────────────────────────────────────────────────
    # PIPELINE SUMMARY
    # ──────────────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("  V5 PIPELINE COMPLETE — SUMMARY (Layout Intelligence)")
    print("=" * 70)
    print(f"    Stage 1 (pdf2htmlEX):      layout.html           → {len(raw_html):,} chars, {len(text_divs_1)} spans")
    print(f"    Stage 2 (LayoutIntel):     layout_corrected.html → {x_count_corr} x-classes, {'CSS fixed' if css_changed else 'no fixes'}")
    print(f"    Stage 3 (LlamaParse):      semantic.json          → {len(sem_pages)} pages")
    print(f"    Stage 4 (LLM):            plan.json              → {n_headers} headers, {n_tables} tables, {n_kv} kv ({coverage:.1f}% coverage)")
    print(f"    Stage 5 (DOMTransformer):  final.html             → {data_sem_count} semantic attrs, {role_count} role attrs")
    print()
    print(f"    Output files:")
    print(f"      {layout_html_file}")
    print(f"      {corrected_path}")
    print(f"      {sem_path}")
    print(f"      {plan_path}")
    print(f"      {final_path}")
    if x_count_final == 0 and x_count_orig > 0:
        print(f"\n    [!] CRITICAL: x-position CSS destroyed — output will render blank!")
    elif data_sem_count == 0:
        print(f"\n    [!] WARNING: No semantic attributes added")
    else:
        print(f"\n    [OK] Layout corrected + semantic enrichment applied.")
    print("=" * 70)


if __name__ == "__main__":
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
    LLAMA_CLOUD_API_KEY = os.getenv("LLAMA_CLOUD_API_KEY", "")
    
    _tests_dir = os.path.dirname(os.path.abspath(__file__))
    PDF_FILE = os.path.join(_tests_dir, "test_files", "test_pdf.pdf")
    
    if not OPENROUTER_API_KEY or not LLAMA_CLOUD_API_KEY:
        print("[-] Error: API keys required")
    else:
        run_v5_pipeline(PDF_FILE, OPENROUTER_API_KEY, LLAMA_CLOUD_API_KEY)
