# PDF-to-HTML Pipeline V2: LLM as Classifier

## Problem with V1

The original approach asked the LLM to **regenerate HTML**, which is fundamentally flawed:

```
pdf2htmlEX → layout.html
     ↓
LlamaParse → semantic.json
     ↓
LLM: "Rewrite this HTML with semantic meaning"  ❌
```

**Why this fails:**
1. **Lossy → Lossless transform**: pdf2htmlEX already has pixel-perfect layout. Asking LLM to "preserve positions" while rewriting is mathematically ill-posed
2. **Token waste**: Sending 50KB of HTML + base64 images to LLM
3. **No validation**: No way to verify layout preservation
4. **Model-independent**: Switching from GPT-4o-mini → Claude Sonnet doesn't help because the architecture is wrong

## V2 Architecture: LLM as Classifier

```
pdf2htmlEX → layout.html (TRUTH)
     ↓
LlamaParse → semantic.json
     ↓
LLM → plan.json (CLASSIFICATION)
     ↓
Python → final.html (DETERMINISTIC TRANSFORM)
```

**Key changes:**

### 1. LLM Outputs a Plan, Not HTML

```json
{
  "headers": [0, 1, 2],  // span indices
  "tables": [
    {
      "id": "table1",
      "header_rows": [[10, 11, 12]],
      "data_rows": [[13, 14, 15], [16, 17, 18]]
    }
  ],
  "key_value_pairs": [
    {"key_id": 20, "value_id": 21}
  ]
}
```

### 2. Python Applies Plan Deterministically

```python
class DOMTransformer:
    def apply(self, html, plan):
        soup = BeautifulSoup(html, 'html.parser')
        text_divs = soup.find_all('div', class_='t')
        
        # Mark headers
        for idx in plan["headers"]:
            text_divs[idx]['data-semantic'] = 'header'
        
        # Mark tables
        for table in plan["tables"]:
            for row in table["data_rows"]:
                for cell_idx in row:
                    text_divs[cell_idx]['role'] = 'cell'
        
        return str(soup)  # Positions UNTOUCHED
```

**Benefits:**
- ✅ **Zero pixel drift**: Layout never touched
- ✅ **Deterministic**: Same input → same output
- ✅ **Testable**: Plan is pure JSON
- ✅ **Fast**: Smaller prompts, deterministic transform
- ✅ **Debuggable**: Can inspect plan.json

## Usage

```bash
python pdf2htmlEX_llama_pipeline_v2.py
```

**Output:**
```
output_files/pdf2htmlEX_llama_pipeline_v2/
├── layout.html           # Original pdf2htmlEX (UNCHANGED)
├── semantic_plan.json    # LLM classification
└── final.html            # Layout + semantic annotations
```

## Next Steps

### Enhance Classification

Currently, the LLM uses simple span indices. For production:

1. **Add geometric analysis**:
   ```python
   def detect_tables_by_geometry(soup):
       """
       Detect tables by:
       - Vertical alignment (same x-coordinates)
       - Repeating patterns (grid structure)
       - Bbox clustering
       """
       pass
   ```

2. **Use LLM only for ambiguity**:
   - Tables with clear grid → Python detects
   - Complex headers → LLM classifies
   - This minimizes LLM calls

3. **Add validation**:
   ```python
   def validate_plan(plan, html):
       """Verify span IDs exist, no overlaps, etc."""
       pass
   ```

### Real Production Setup

```python
class HybridPipeline:
    def process(self, html, semantic_json):
        # 1. Python detects obvious patterns
        geometry_plan = self.detect_geometry(html)
        
        # 2. LLM classifies ambiguous cases
        ambiguous_spans = self.find_ambiguous(html, geometry_plan)
        llm_plan = self.llm.classify(ambiguous_spans, semantic_json)
        
        # 3. Merge plans
        final_plan = self.merge(geometry_plan, llm_plan)
        
        # 4. Apply
        return self.transformer.apply(html, final_plan)
```

## Why This Is Correct

**Compiler vs. Generator:**
- **Wrong**: Ask LLM to compile layout → HTML (non-deterministic)
- **Right**: Use LLM for high-level understanding, Python for precise transforms

**Separation of Concerns:**
- LLM: Semantic understanding ("this group of spans is a table")
- Python: Precise DOM manipulation (add attributes, maintain positions)

**Verifiable:**
- V1: Can't verify layout preservation
- V2: Can diff layout.html vs final.html - positions identical, only attributes added

## Comparison

| Aspect | V1 (Generator) | V2 (Classifier) |
|--------|----------------|-----------------|
| **Pixel fidelity** | ❌ Risky | ✅ Guaranteed |
| **Determinism** | ❌ Varies | ✅ Always |
| **Token usage** | ❌ ~50KB | ✅ ~10KB |
| **Speed** | ❌ Slow | ✅ Fast |
| **Debuggability** | ❌ HTML soup | ✅ Clean JSON |
| **Model dependency** | ❌ High | ✅ Low |

## Key Insight

> "Never ask an LLM to regenerate pixel-perfect layout. That's a compiler problem, not a reasoning problem."

The bottleneck was never the model - it was asking the model to do the wrong task.
