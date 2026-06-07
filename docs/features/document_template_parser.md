# Document Template Parser & Engine

**[← Back to Main Architecture Overview](../main.md)**

## User Story
*As an Operations Clerk, I want to upload raw PDF/Excel invoices so the system can automatically extract line items and generate a clean, editable digital preview.*

## Description
A robust system for parsing, repairing, and rendering document templates (e.g., invoices, quotations). It combines traditional parsers (like XLSX) with LLM-powered extraction (LlamaParse, Gemini, Claude, Kimi) and includes an automated JSX repair mechanism to ensure valid React components are generated for live document previews.

## Layer & Hierarchy Structure
```text
backend/feature/document_template_parser/
├── api/                         # API endpoints for template processing
├── components/                  # UI components for template generation
├── graph/                       # LangGraph workflows for parsing
├── prompts/                     # LLM instructions for extraction and repair
└── services/                    # Core parsing and processing services
    ├── claude/                  # Claude AI integration
    ├── gemini/                  # Gemini AI integration
    ├── kimi/                    # Kimi AI integration
    ├── llamaparse/              # LlamaParse integration
    ├── preprocessor/            # Document preprocessing
    └── validation/              # Schema and output validation

frontend/src/components/
└── TemplatePreviewPanel.jsx     # Global component for rendering parsed templates
```

## Backend References
- **Parsers:** 
  - [`backend/feature/document_template_parser/services/xlsx_parser.py`](../../backend/feature/document_template_parser/services/xlsx_parser.py)
    - `def parse_xlsx_for_template(file_path: str) -> Dict[str, Any]:`
  - [`backend/feature/document_template_parser/services/llama_pdf_parser.py`](../../backend/feature/document_template_parser/services/llama_pdf_parser.py)
    - `class LlamaPDFParser(IPDFParser):`
- **Template Aggregation:** [`backend/feature/document_template_parser/services/template_aggregator.py`](../../backend/feature/document_template_parser/services/template_aggregator.py)
  - `def aggregate_schemas(doc_type: str) -> Optional[Dict[str, Any]]:`
- **JSX Repair:** [`backend/feature/document_template_parser/services/jsx_repair.py`](../../backend/feature/document_template_parser/services/jsx_repair.py)
  - `def repair_jsx(jsx_code: str) -> Tuple[str, list[str]]:`

## Frontend References
- **Template Preview:** [`frontend/src/components/TemplatePreviewPanel.jsx`](../../frontend/src/components/TemplatePreviewPanel.jsx)
  - `export default function TemplatePreviewPanel({ ... })`
- **Pipeline Progress UI:** [`frontend/src/features/finance-reconciliation/components/reconcile-chat/TemplatePipelineProgressBubble.tsx`](../../frontend/src/features/finance-reconciliation/components/reconcile-chat/TemplatePipelineProgressBubble.tsx)
  - `export function TemplatePipelineProgressBubble({ ... })`

---

## Pipeline Flow

### Full Pipeline (Steps 0–8)

```
 PDF Upload
     │
     ▼
┌──────────────────────┐
│  Step 0: Preprocess  │  pipeline.py:step_0_preprocess
│                      │──▶ screenshot.png
└──────────┬───────────┘
           │
      ┌────┴─────┐              (parallel)
      ▼          ▼
┌──────────┐  ┌──────────┐
│ Step 1a  │  │ Step 1b  │   llama_pdf_parser.py / kimi
│ Llama    │  │ Kimi     │
│ Parse    │  │ Layout   │
└────┬─────┘  └────┬─────┘
     │              │
     └──────┬───────┘
            ▼
   ┌─────────────────┐
   │  Step 2: Merge  │  Claude merge → merged_jsx
   └────────┬────────┘
            │
     ┌──────┴──────────────────┐    (parallel)
     ▼                         ▼
┌──────────────┐     ┌──────────────────┐
│ Steps 3–6   │     │ Step 7b          │  table column inference
│ Validate &  │     │ Schema Infer     │──▶ table_schema
│ Refine      │     └────────┬─────────┘
└──────┬───────┘              │
       │                      │
       └──────────┬───────────┘
                  ▼
        ┌──────────────────┐
        │  Step 7          │  templatize_service.py
        │  Templatize      │──▶ { template_jsx, props_schema } (raw)
        └────────┬─────────┘
                 │
                 ▼
        ┌──────────────────┐
        │  Post-Process    │  post_process.py:post_process_template_payload
        │                  │──▶ { template_jsx, props_schema } (cleaned)
        └────────┬─────────┘
                 │
                 ▼
        ┌──────────────────┐
        │  Step 8          │  pipeline.py:step_8_final_output
        │  Final Output    │──▶ .jsx + _schema.json + preview.html
        └────────┬─────────┘
                 │
                 ▼
        ┌──────────────────┐
        │  Aggregator      │  template_aggregator.py
        │                  │──▶ _learned.json
        └──────────────────┘
```

### Schema Birth: Raw vs Post-Processed

```
props_schema (raw from Claude)         props_schema (after post-process)
─────────────────────────────         ───────────────────────────────────
{                                     {
  "type": "object",                     "type": "object",
  "properties": {                       "properties": {
    "customer_name": {                    "customer_name": {
      "type": "string",                    "type": "string",
      "default": "ABC Ltd"  ◄── raw        "default": "{{customer_name}}",◄── placeholdered
    },                                      "source": "extract"           ◄── agent fills from user/doc
    "invoice_number": {                   },
      "type": "string",                   "invoice_number": {
      "default": "INV-001"  ◄── raw        "type": "string",
    },                                      "default": "INV-{year}-{seq}",◄── format pattern (resolved at runtime)
    "remarks": {                            "source": "pattern"           ◄── numbering engine resolves tokens
      "type": "string",                   },
      "default": "Terms..."  ◄── raw      "remarks": {
    },                                      "type": "string",
    "company_name": {                       "default": "Terms...",        ◄── kept as-is
      "type": "string",                    "source": "boilerplate"        ◄── stable text, editable
      "default": "ACME"                  },
    }                                     "company_name": {
  }                                         "type": "string",
}                                           "default": "ACME",
                                            "source": "constant",         ◄── company identity, never changes
                                            "x-static": true              ◄── hidden from form
                                        },
                                        "signature_map": { ... },         ◄── injected
                                        "logo_map": { ... }               ◄── injected
                                      },
                                      "x-external-components": [...]      ◄── injected
                                    }
```

### Post-Process Transformation Chain

```
  props_schema (raw from LLM)
         │
         ▼
  ┌─────────────────────────────────┐
  │ 1. Mark STATIC_PROP_KEYS       │  company_name, company_address, ...
  │    source="constant"            │  x-static=true
  │    Remove from required[]       │
  ├─────────────────────────────────┤
  │ 2. Mark interactive             │  x-ui-state=true
  ├─────────────────────────────────┤
  │ 3. _sanitize_schema_defaults()  │  See decision tree below
  ├─────────────────────────────────┤
  │ 4. _apply_numbering_patterns()  │  *_number → source="pattern" + format
  ├─────────────────────────────────┤
  │ 5. ensure_signature_schema()    │  Inject signature_map property
  ├─────────────────────────────────┤
  │ 6. ensure_logo_schema()         │  Inject logo_map if LogoUploader used
  ├─────────────────────────────────┤
  │ 7. x-external-components       │  ["SignatureField", "LogoUploader"]
  └─────────────────────────────────┘
         │
         ▼
  props_schema (post-processed)
```

### _sanitize_schema_defaults Decision Tree

```
  For each (key, prop) in properties:
        │
        ├── key ∈ KEEP_ORIGINAL? ──yes──▶ keep value, tag source="boilerplate"
        │   (remarks, terms_and_conditions,       (stable text, editable)
        │    interactive, signature_map, logo_map)
        │
        ├── key ends *_number/*_no? ──yes──▶ keep value, tag source="boilerplate"
        │                                    (_apply_numbering_patterns may
        │                                     overwrite to source="pattern" later)
        │
        ├── x-ui-state set? ──yes──▶ skip (no change)
        │
        └── type == "string" & has default?
              │
              ├── starts with "{{" ? ──yes──▶ skip (already placeholder)
              │
              ├── signer name field & non-empty? ──yes──▶ keep, tag source="constant"
              │
              └── else ──▶ replace default with "{{key}}", tag source="extract"
```

### Final Output Files

```
template_storage/{doc_type}/
├── {name}.jsx                    ◄── Interactive React component
├── {name}_schema.json            ◄── Post-processed props_schema
├── {name}.adjustments.json       ◄── Layout tweaks (optional)
└── _learned.json                 ◄── Aggregated from ALL *_schema.json
     ├── fields.required/optional ◄── Cross-template field presence
     ├── company_defaults         ◄── Fields with source="constant"
     ├── numbering                ◄── Pattern from {year}/{sequence} tokens
     ├── item_columns             ◄── Confirmed/sometimes columns
     └── currency                 ◄── Detected currency code
```

### Schema Annotations Quick Reference

| Annotation | Meaning | Agent action | Set by |
|---|---|---|---|
| `source: "extract"` | Agent fills from user chat / uploaded doc | Prompt user or extract | post_process |
| `source: "constant"` | Company identity, never changes | Use as-is | post_process |
| `source: "pattern"` | Numbering format with `{tokens}` | Resolve via numbering engine | _apply_numbering_patterns |
| `source: "boilerplate"` | Company standard text, stable but editable | Pre-fill, allow override | post_process |
| `source: "backend"` | Auto-generated by server | Skip | field config API |
| `source: "frontend"` | UI-only control | Skip | field config API |
| `x-static: true` | Hardcoded in JSX, hidden from edit form | — | post_process |
| `x-ui-state: true` | UI control flag, not document data | — | post_process |
| `x-external-components` | Components the renderer must provide | — | post_process |

---
*See also:*
- [Finance Agent & Graph Workflow](finance_agent.md)
- [Finance Reconciliation Engine](reconcile_engine.md)