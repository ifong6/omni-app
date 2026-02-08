"""
PDF-to-HTML Pipeline V4: Dual-Layer Approach

Architecture:
1. Visual layer: Keep pdf2htmlEX absolute positioning (pixel-perfect)
2. Semantic layer: Add hidden proper HTML tables for accessibility/scraping
3. Both layers coexist in same document
"""

import os
import re
import json
import fitz
from pathlib import Path
from openai import OpenAI
from llama_parse import LlamaParse
from bs4 import BeautifulSoup
from dotenv import load_dotenv

_repo_root = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=_repo_root / ".env.local", override=True)


class SemanticPlanner:
    """LLM outputs classification plan"""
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
  ],
  "lists": [
    {{"id": "list1", "items": ["<span_id>", "<span_id>"]}}
  ]
}}

CRITICAL: For key-value pairs, key_id and value_id must be DIFFERENT spans.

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
                {"role": "system", "content": "Output ONLY valid JSON. No markdown fences."},
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )
        
        result = response.choices[0].message.content.strip()
        result = re.sub(r'^```json\s*|\s*```$', '', result, flags=re.MULTILINE)
        
        try:
            return json.loads(result)
        except json.JSONDecodeError as e:
            print(f"[!] Failed to parse: {e}")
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


class DualLayerTransformer:
    """
    Creates dual-layer output:
    1. Visual layer: Original pdf2htmlEX (absolute positioning)
    2. Semantic layer: Proper HTML tables (hidden, for accessibility)
    """
    
    def apply(self, html, plan):
        soup = BeautifulSoup(html, 'html.parser')
        text_divs = soup.find_all('div', class_=lambda x: x and 't ' in x)
        
        # Phase 1: Add attributes to visual layer
        self._annotate_visual_layer(text_divs, plan)
        
        # Phase 2: Create hidden semantic layer
        semantic_container = self._create_semantic_layer(text_divs, plan)
        
        # Insert semantic layer before closing body
        body = soup.find('body')
        if body and semantic_container:
            body.append(semantic_container)
        
        return str(soup)
    
    def _annotate_visual_layer(self, text_divs, plan):
        """Add data-semantic attributes to existing divs"""
        # Mark headers
        for header_idx_str in plan.get("headers", []):
            idx = int(header_idx_str.replace("span_", ""))
            if idx < len(text_divs):
                text_divs[idx]['data-semantic'] = 'header'
                text_divs[idx]['role'] = 'heading'
        
        # Mark tables
        for table in plan.get("tables", []):
            table_id = table.get("id", "unknown")
            for row in table.get("header_rows", []):
                for cell_idx_str in row:
                    idx = int(cell_idx_str.replace("span_", ""))
                    if idx < len(text_divs):
                        text_divs[idx]['data-semantic'] = f'table-{table_id}-header'
                        text_divs[idx]['role'] = 'columnheader'
            
            for row in table.get("data_rows", []):
                for cell_idx_str in row:
                    idx = int(cell_idx_str.replace("span_", ""))
                    if idx < len(text_divs):
                        text_divs[idx]['data-semantic'] = f'table-{table_id}-cell'
                        text_divs[idx]['role'] = 'cell'
        
        # Mark key-value pairs
        for kv in plan.get("key_value_pairs", []):
            key_idx = int(kv.get("key_id", "span_0").replace("span_", ""))
            value_idx = int(kv.get("value_id", "span_0").replace("span_", ""))
            
            if key_idx < len(text_divs):
                text_divs[key_idx]['data-semantic'] = 'key'
            if value_idx < len(text_divs):
                text_divs[value_idx]['data-semantic'] = 'value'
    
    def _create_semantic_layer(self, text_divs, plan):
        """Create hidden semantic HTML structure"""
        soup = BeautifulSoup("", 'html.parser')
        
        container = soup.new_tag('div', **{
            'class': 'semantic-layer',
            'style': 'position: absolute; left: -9999px; top: 0;',
            'aria-hidden': 'false'
        })
        
        # Add headers
        for header_idx_str in plan.get("headers", []):
            idx = int(header_idx_str.replace("span_", ""))
            if idx < len(text_divs):
                h1 = soup.new_tag('h1')
                h1.string = text_divs[idx].get_text(strip=True)
                container.append(h1)
        
        # Add tables
        for table_plan in plan.get("tables", []):
            table_tag = self._build_table(soup, text_divs, table_plan)
            if table_tag:
                container.append(table_tag)
        
        # Add key-value pairs as definition list
        if plan.get("key_value_pairs"):
            dl = soup.new_tag('dl')
            for kv in plan.get("key_value_pairs", []):
                key_idx = int(kv.get("key_id", "span_0").replace("span_", ""))
                value_idx = int(kv.get("value_id", "span_0").replace("span_", ""))
                
                if key_idx < len(text_divs):
                    dt = soup.new_tag('dt')
                    dt.string = text_divs[key_idx].get_text(strip=True)
                    dl.append(dt)
                
                if value_idx < len(text_divs):
                    dd = soup.new_tag('dd')
                    dd.string = text_divs[value_idx].get_text(strip=True)
                    dl.append(dd)
            
            if dl.contents:
                container.append(dl)
        
        return container if container.contents else None
    
    def _build_table(self, soup, text_divs, table_plan):
        """Build actual HTML table from plan"""
        table = soup.new_tag('table', **{'class': 'semantic-table'})
        
        # Add header rows
        if table_plan.get("header_rows"):
            thead = soup.new_tag('thead')
            for row_indices in table_plan["header_rows"]:
                tr = soup.new_tag('tr')
                for cell_idx_str in row_indices:
                    idx = int(cell_idx_str.replace("span_", ""))
                    if idx < len(text_divs):
                        th = soup.new_tag('th')
                        th.string = text_divs[idx].get_text(strip=True)
                        tr.append(th)
                thead.append(tr)
            table.append(thead)
        
        # Add data rows
        if table_plan.get("data_rows"):
            tbody = soup.new_tag('tbody')
            for row_indices in table_plan["data_rows"]:
                tr = soup.new_tag('tr')
                for cell_idx_str in row_indices:
                    idx = int(cell_idx_str.replace("span_", ""))
                    if idx < len(text_divs):
                        td = soup.new_tag('td')
                        td.string = text_divs[idx].get_text(strip=True)
                        tr.append(td)
                tbody.append(tr)
            table.append(tbody)
        
        return table if table.contents else None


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


def run_v4_pipeline(pdf_path, openai_key, llama_key):
    """V4: Dual-layer (visual + semantic)"""
    output_dir = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "output_files", "pdf2htmlEX_Llama_gpt_pipeline_v4"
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
    if text_divs_1:
        print(f"    First 3 spans:")
        for i, div in enumerate(text_divs_1[:3]):
            txt = div.get_text(strip=True)[:80]
            print(f"      [{i}] \"{txt}\"")
        print(f"    Last 2 spans:")
        for i, div in enumerate(text_divs_1[-2:], start=len(text_divs_1) - 2):
            txt = div.get_text(strip=True)[:80]
            print(f"      [{i}] \"{txt}\"")
    print("-" * 70)

    # ──────────────────────────────────────────────────────────────────
    # STAGE 2: LlamaParse → semantic.json
    # ──────────────────────────────────────────────────────────────────
    analyzer = SemanticAnalyzer(llama_key)
    semantic_data = analyzer.analyze(pdf_path)

    # ── STAGE 2 RESULT ──
    sem_entry = semantic_data[0] if semantic_data else {}
    sem_pages = sem_entry.get("pages", []) if isinstance(sem_entry, dict) else []
    print("\n" + "=" * 70)
    print("  STAGE 2 RESULT: LlamaParse → semantic.json")
    print("=" * 70)
    print(f"    Result type:     {type(semantic_data).__name__}")
    print(f"    Top-level items: {len(semantic_data) if semantic_data else 0}")
    print(f"    Pages parsed:    {len(sem_pages)}")
    if isinstance(sem_entry, dict):
        print(f"    Top-level keys:  {list(sem_entry.keys())}")
    for pi, page in enumerate(sem_pages[:3]):
        if isinstance(page, dict):
            md = page.get("md", page.get("text", ""))
            items = page.get("items", [])
            print(f"    Page {pi}:")
            if isinstance(items, list) and items:
                print(f"      Items: {len(items)}")
                for j, item in enumerate(items[:3]):
                    if isinstance(item, dict):
                        print(f"        [{j}] type={item.get('type', '?')}  \"{str(item.get('value', item.get('text', '')))[:60]}\"")
            elif isinstance(md, str) and md:
                print(f"      Markdown preview: \"{md[:120]}\"")

    sem_path = os.path.join(output_dir, "semantic_raw.json")
    with open(sem_path, "w", encoding="utf-8") as f:
        json.dump(semantic_data, f, indent=2, ensure_ascii=False, default=str)
    print(f"    Saved to:        {sem_path}")
    print("-" * 70)

    # ──────────────────────────────────────────────────────────────────
    # STAGE 3: LLM → plan.json (CLASSIFICATION)
    # ──────────────────────────────────────────────────────────────────
    planner = SemanticPlanner(openai_key)
    plan = planner.make_plan(raw_html, sem_entry)

    plan_path = os.path.join(output_dir, "semantic_plan.json")
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)

    # ── STAGE 3 RESULT ──
    n_headers = len(plan.get("headers", []))
    n_tables = len(plan.get("tables", []))
    n_kv = len(plan.get("key_value_pairs", []))
    n_lists = len(plan.get("lists", []))
    total_span_refs = (
        n_headers
        + sum(
            sum(len(r) for r in t.get("header_rows", []))
            + sum(len(r) for r in t.get("data_rows", []))
            for t in plan.get("tables", [])
        )
        + n_kv * 2
        + sum(len(lst.get("items", [])) for lst in plan.get("lists", []))
    )
    coverage = (total_span_refs / len(text_divs_1) * 100) if text_divs_1 else 0

    print("\n" + "=" * 70)
    print("  STAGE 3 RESULT: LLM → plan.json (CLASSIFICATION)")
    print("=" * 70)
    print(f"    Model:           {planner.model}")
    print(f"    Saved to:        {plan_path}")
    print(f"    Plan JSON size:  {os.path.getsize(plan_path):,} bytes")
    print(f"    Headers:         {n_headers} spans")
    if plan.get("headers"):
        print(f"      IDs: {plan['headers'][:10]}{'...' if n_headers > 10 else ''}")
    print(f"    Tables:          {n_tables}")
    for t in plan.get("tables", []):
        hr = sum(len(r) for r in t.get("header_rows", []))
        dr = sum(len(r) for r in t.get("data_rows", []))
        print(f"      {t.get('id', '?')}: {len(t.get('header_rows', []))} hdr rows ({hr} cells), {len(t.get('data_rows', []))} data rows ({dr} cells)")
    print(f"    Key-value pairs: {n_kv}")
    for kv in plan.get("key_value_pairs", [])[:5]:
        print(f"      key={kv.get('key_id')} → value={kv.get('value_id')}")
    if n_kv > 5:
        print(f"      ... and {n_kv - 5} more")
    print(f"    Lists:           {n_lists}")
    for lst in plan.get("lists", []):
        print(f"      {lst.get('id', '?')}: {len(lst.get('items', []))} items")
    print(f"    Total span refs: {total_span_refs} / {len(text_divs_1)} ({coverage:.1f}% coverage)")
    if coverage < 20:
        print(f"    [!] WARNING: Low coverage — LLM may not be matching spans correctly")
    print("-" * 70)

    # ──────────────────────────────────────────────────────────────────
    # STAGE 4: DualLayerTransformer → final.html (VISUAL + SEMANTIC)
    # ──────────────────────────────────────────────────────────────────
    transformer = DualLayerTransformer()
    final_html = transformer.apply(raw_html, plan)

    final_path = os.path.join(output_dir, "final.html")
    with open(final_path, "w", encoding="utf-8") as f:
        f.write(final_html)

    # ── STAGE 4 RESULT ──
    data_sem_count = final_html.count("data-semantic=")
    role_count = final_html.count("role=")
    sem_layer_count = final_html.count("semantic-layer")
    sem_table_count = final_html.count("semantic-table")
    size_diff = len(final_html) - len(raw_html)
    is_identical = raw_html == final_html

    print("\n" + "=" * 70)
    print("  STAGE 4 RESULT: DualLayerTransformer → final.html")
    print("=" * 70)
    print(f"    Output file:          {final_path}")
    print(f"    layout.html size:     {len(raw_html):,} chars")
    print(f"    final.html size:      {len(final_html):,} chars")
    print(f"    Size delta:           {'+' if size_diff >= 0 else ''}{size_diff:,} chars")
    print(f"    Visual layer:")
    print(f"      data-semantic attrs:  {data_sem_count}")
    print(f"      role attrs added:     {role_count}")
    print(f"    Semantic layer:")
    print(f"      .semantic-layer:      {'YES' if sem_layer_count > 0 else 'NO (missing!)'}")
    print(f"      .semantic-table:      {sem_table_count} tables")
    print(f"    Byte-identical:       {'YES (nothing changed!)' if is_identical else 'NO (dual-layer applied)'}")

    if data_sem_count > 0:
        soup_final = BeautifulSoup(final_html, "html.parser")
        annotated = soup_final.find_all(attrs={"data-semantic": True})
        print(f"    Annotated visual spans: {len(annotated)}")
        print(f"    Sample (first 5):")
        for i, el in enumerate(annotated[:5]):
            sem = el.get("data-semantic", "")
            role = el.get("role", "")
            txt = el.get_text(strip=True)[:60]
            print(f"      [{i}] semantic=\"{sem}\" role=\"{role}\" → \"{txt}\"")

        # Show semantic layer content
        sem_layer = soup_final.find("div", class_="semantic-layer")
        if sem_layer:
            h_tags = sem_layer.find_all("h1")
            tbl_tags = sem_layer.find_all("table")
            dl_tags = sem_layer.find_all("dl")
            print(f"    Semantic layer contents:")
            print(f"      <h1> headers:  {len(h_tags)}")
            print(f"      <table> tags:  {len(tbl_tags)}")
            print(f"      <dl> lists:    {len(dl_tags)}")
    print("-" * 70)

    # ──────────────────────────────────────────────────────────────────
    # PIPELINE SUMMARY
    # ──────────────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("  V4 PIPELINE COMPLETE — SUMMARY (Dual-Layer)")
    print("=" * 70)
    print(f"    Stage 1 (pdf2htmlEX):  layout.html     → {len(raw_html):,} chars, {len(text_divs_1)} spans, {len(pages_1)} pages")
    print(f"    Stage 2 (LlamaParse):  semantic.json    → {len(sem_pages)} pages parsed")
    print(f"    Stage 3 (LLM):        plan.json        → {n_headers} headers, {n_tables} tables, {n_kv} kv-pairs, {n_lists} lists ({coverage:.1f}% coverage)")
    print(f"    Stage 4 (DualLayer):   final.html      → {data_sem_count} visual attrs + {sem_table_count} semantic tables, {'+' if size_diff >= 0 else ''}{size_diff:,} chars delta")
    print()
    print(f"    Output files:")
    print(f"      {layout_html_file}")
    print(f"      {sem_path}")
    print(f"      {plan_path}")
    print(f"      {final_path}")
    if is_identical:
        print(f"\n    [!] CRITICAL: final.html == layout.html — no enrichment applied!")
    elif data_sem_count == 0 and sem_layer_count == 0:
        print(f"\n    [!] WARNING: No visual or semantic layer found in final.html")
    else:
        print(f"\n    [OK] Dual-layer enrichment applied.")
        print(f"         Visual layer: pixel-perfect (original positions)")
        print(f"         Semantic layer: hidden HTML tables for accessibility")
    print("=" * 70)


if __name__ == "__main__":
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
    LLAMA_CLOUD_API_KEY = os.getenv("LLAMA_CLOUD_API_KEY", "")
    
    _tests_dir = os.path.dirname(os.path.abspath(__file__))
    PDF_FILE = os.path.join(_tests_dir, "test_files", "test_pdf.pdf")
    
    if not OPENROUTER_API_KEY or not LLAMA_CLOUD_API_KEY:
        print("[-] Error: API keys required")
    else:
        run_v4_pipeline(PDF_FILE, OPENROUTER_API_KEY, LLAMA_CLOUD_API_KEY)
