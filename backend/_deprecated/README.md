# Deprecated Code Archive

These modules are **no longer used** in the active codebase. They have been
archived here for reference only.

## What replaced them

| Archived module | Replaced by |
|---|---|
| `core_extraction/template_extractor.py` | `feature/template_engine/extract/llama_pdf_extractor.py` (vision-based PDF extraction via LlamaParse) |
| `core_extraction/models.py` | `feature/template_engine/models/template_models.py` |
| `core_extraction/quote_extractor.py` | Not yet reimplemented (quotation conversion is a placeholder) |
| `core_html/generator.py` | `feature/template_engine/transform/html_postprocess.py` (HTML is now extracted from PDFs, not generated from fields) |
| `core_html/autofill.py` | `feature/template_engine/load/template_hydrator.py` |
| `core_html/sanitizer.py` | Was already a placeholder |
| `TemplateService_old.py` | `feature/template_engine/service.py` (single source of truth, no duplicate) |
| `template_db_old.py` | `feature/template_engine/load/repositories/template_repo.py` |

## Why these were archived

The old pipeline used `LlamaExtract` to extract field structures, then **generated**
HTML from templates (`core/html/generator.py`). The new pipeline uses `LlamaParse`
to extract the **actual HTML layout** from PDFs, then transforms/cleans it. This
produces much higher fidelity output.

The constants from `core/constants.py` have been moved to `shared/constants.py`
and remain active.
