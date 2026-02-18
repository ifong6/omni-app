"""
PDF-to-HTML pipeline V2: LLM as CLASSIFIER, not GENERATOR

Standalone runner — imports shared components from the main pipeline module.
Outputs to a separate directory (pdf2htmlEX_llama_pipeline_v2/) for comparison.
"""

import os
import json
from tests.pdf2htmlEX_Llama_gpt_pipeline import (
    VisualRenderer,
    SemanticAnalyzer,
    SemanticPlanner,
    DOMTransformer,
)
from dotenv import load_dotenv
from pathlib import Path
from bs4 import BeautifulSoup

# Load env
_repo_root = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=_repo_root / ".env.local", override=True)


def run_v2_pipeline(pdf_path, openai_key, llama_key):
    """
    V2 Pipeline (separate output dir for comparison):
    1. pdf2htmlEX  -> layout.html   (UNCHANGED)
    2. LlamaParse  -> semantic.json (UNCHANGED)
    3. LLM         -> plan.json     (classifier only)
    4. Python      -> final.html    (deterministic transform)
    """
    output_dir = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "output_files", "pdf2htmlEX_llama_pipeline_v2"
    )

    # Clean output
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

    # Save raw semantic JSON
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

    # Save plan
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
    # STAGE 4: Python → final.html (DETERMINISTIC TRANSFORM)
    # ──────────────────────────────────────────────────────────────────
    transformer = DOMTransformer()
    final_html = transformer.apply(raw_html, plan)

    # Save final output
    final_path = os.path.join(output_dir, "final.html")
    with open(final_path, "w", encoding="utf-8") as f:
        f.write(final_html)

    # ── STAGE 4 RESULT ──
    data_sem_count = final_html.count("data-semantic=")
    role_count = final_html.count("role=")
    size_diff = len(final_html) - len(raw_html)
    is_identical = raw_html == final_html

    print("\n" + "=" * 70)
    print("  STAGE 4 RESULT: Python → final.html (DETERMINISTIC TRANSFORM)")
    print("=" * 70)
    print(f"    Output file:          {final_path}")
    print(f"    layout.html size:     {len(raw_html):,} chars")
    print(f"    final.html size:      {len(final_html):,} chars")
    print(f"    Size delta:           {'+' if size_diff >= 0 else ''}{size_diff:,} chars")
    print(f"    data-semantic attrs:  {data_sem_count}")
    print(f"    role attrs added:     {role_count}")
    print(f"    Byte-identical:       {'YES (nothing changed!)' if is_identical else 'NO (enrichment applied)'}")

    # Show sample annotated spans
    if data_sem_count > 0:
        soup_final = BeautifulSoup(final_html, "html.parser")
        annotated = soup_final.find_all(attrs={"data-semantic": True})
        print(f"    Annotated spans:      {len(annotated)}")
        print(f"    Sample annotated spans (first 5):")
        for i, el in enumerate(annotated[:5]):
            sem = el.get("data-semantic", "")
            role = el.get("role", "")
            txt = el.get_text(strip=True)[:60]
            print(f"      [{i}] semantic=\"{sem}\" role=\"{role}\" → \"{txt}\"")
    print("-" * 70)

    # ──────────────────────────────────────────────────────────────────
    # PIPELINE SUMMARY
    # ──────────────────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    print("  V2 PIPELINE COMPLETE — SUMMARY")
    print("=" * 70)
    print(f"    Stage 1 (pdf2htmlEX):  layout.html     → {len(raw_html):,} chars, {len(text_divs_1)} spans, {len(pages_1)} pages")
    print(f"    Stage 2 (LlamaParse):  semantic.json    → {len(sem_pages)} pages parsed")
    print(f"    Stage 3 (LLM):        plan.json        → {n_headers} headers, {n_tables} tables, {n_kv} kv-pairs, {n_lists} lists ({coverage:.1f}% coverage)")
    print(f"    Stage 4 (Python):      final.html      → {data_sem_count} semantic attrs, {role_count} role attrs, {'+' if size_diff >= 0 else ''}{size_diff:,} chars delta")
    print()
    print(f"    Output files:")
    print(f"      {layout_html_file}")
    print(f"      {sem_path}")
    print(f"      {plan_path}")
    print(f"      {final_path}")
    if is_identical:
        print(f"\n    [!] CRITICAL: final.html == layout.html — no enrichment applied!")
    elif data_sem_count == 0:
        print(f"\n    [!] WARNING: No data-semantic attributes found in final.html")
    else:
        print(f"\n    [OK] Pipeline succeeded — semantic enrichment applied.")
    print("=" * 70)


if __name__ == "__main__":
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
    LLAMA_CLOUD_API_KEY = os.getenv("LLAMA_CLOUD_API_KEY", "")

    _tests_dir = os.path.dirname(os.path.abspath(__file__))
    PDF_FILE = os.path.join(_tests_dir, "test_files", "test_pdf.pdf")

    if not OPENROUTER_API_KEY or not LLAMA_CLOUD_API_KEY:
        print("[-] Error: API keys required")
    else:
        run_v2_pipeline(PDF_FILE, OPENROUTER_API_KEY, LLAMA_CLOUD_API_KEY)
