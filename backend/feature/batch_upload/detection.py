"""
Single-file detection logic for Stage 1 (numbering + doc type + template naming).

Extracted from template_controller.py to provide a single canonical
implementation for both single-file and batch uploads.
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid as uuid_mod
from pathlib import Path
from typing import Any, Dict, List, Optional

from api.utils import cleanup_file
from feature.job_registry import load_all_patterns
from util_services.prompt_registry import job_types
from shared.constants import BATCH_CACHE_DIR

from .logging_context import get_batch_logger
from .models import DocNumberSegment, ExtractedDocInfo

logger = get_batch_logger(__name__)

# ── Disk-backed cache for Stage 1 → Stage 2 handoff ──

_NUMBERING_JOB_TTL_SECONDS = 1800  # 30 minutes


class DiskBackedJobCache:
    """Dict-like cache backed by per-job JSON files.

    Survives Flask debug-mode restarts by persisting each entry to disk.
    """

    def __init__(self, cache_dir: Path):
        self._dir = cache_dir
        self._dir.mkdir(parents=True, exist_ok=True)
        self._mem: Dict[str, Dict[str, Any]] = {}
        self._load_from_disk()

    # ── internal helpers ──

    def _job_path(self, job_id: str) -> Path:
        return self._dir / f"{job_id}.json"

    @staticmethod
    def _serialize(job: Dict[str, Any]) -> Dict[str, Any]:
        """Convert a job dict to a JSON-safe dict (Path → str)."""
        out = dict(job)
        if isinstance(out.get("source_path"), Path):
            out["source_path"] = str(out["source_path"])
        return out

    @staticmethod
    def _deserialize(data: Dict[str, Any]) -> Dict[str, Any]:
        """Restore a job dict from JSON (str → Path for source_path)."""
        if isinstance(data.get("source_path"), str):
            data["source_path"] = Path(data["source_path"])
        return data

    def _load_from_disk(self) -> None:
        """Load all non-expired jobs from disk on startup."""
        now = time.time()
        for fp in self._dir.glob("*.json"):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                if data.get("expires_at", 0) < now:
                    fp.unlink(missing_ok=True)
                    continue
                job_id = data.get("job_id", fp.stem)
                self._mem[job_id] = self._deserialize(data)
            except Exception:
                logger.warning("Failed to load cache file %s — skipping", fp.name)
        if self._mem:
            logger.info("Restored %d job(s) from disk cache", len(self._mem))

    def _persist(self, job_id: str) -> None:
        """Write a single job entry to disk."""
        job = self._mem.get(job_id)
        if job is None:
            return
        try:
            payload = json.dumps(self._serialize(job), ensure_ascii=False, indent=2)
            self._job_path(job_id).write_text(payload, encoding="utf-8")
        except Exception:
            logger.warning("Failed to persist cache for job %s", job_id)

    def _remove_file(self, job_id: str) -> None:
        try:
            self._job_path(job_id).unlink(missing_ok=True)
        except Exception:
            pass

    # ── dict-like API ──

    def __setitem__(self, key: str, value: Dict[str, Any]) -> None:
        self._mem[key] = value
        self._persist(key)

    def __getitem__(self, key: str) -> Dict[str, Any]:
        return self._mem[key]

    def __contains__(self, key: object) -> bool:
        return key in self._mem

    def get(self, key: str, default: Any = None) -> Any:
        return self._mem.get(key, default)

    def pop(self, key: str, *args: Any) -> Any:
        result = self._mem.pop(key, *args)
        self._remove_file(key)
        return result

    def items(self):
        return self._mem.items()

    def persist(self, key: str) -> None:
        """Re-persist an entry after in-place mutation."""
        self._persist(key)

    def evict_expired(self) -> None:
        """Remove expired entries and clean up their temp source files + disk files."""
        now = time.time()
        expired_ids = [
            jid for jid, job in self._mem.items()
            if job.get("expires_at", 0) < now
        ]
        for jid in expired_ids:
            job = self._mem.pop(jid, None)
            self._remove_file(jid)
            if job:
                source_path = job.get("source_path")
                if source_path:
                    cleanup_file(source_path)
                logger.info("Evicted expired numbering job %s", jid)


NUMBERING_JOBS_CACHE = DiskBackedJobCache(BATCH_CACHE_DIR)


def evict_expired_jobs() -> None:
    """Remove expired entries and clean up their temp source files."""
    NUMBERING_JOBS_CACHE.evict_expired()


# ── Serialization helpers ──

def serialize_numbering_rule(rule) -> Optional[Dict[str, Any]]:
    """Serialize a NumberingRule (Pydantic model) to a plain dict for JSON."""
    if rule is None:
        return None
    if isinstance(rule, dict):
        return rule
    if hasattr(rule, "model_dump"):
        data = rule.model_dump()
    elif hasattr(rule, "dict"):
        data = rule.dict()
    else:
        return None

    for seg in data.get("segments", []):
        if hasattr(seg.get("role"), "value"):
            seg["role"] = seg["role"].value
    return data


def serialize_all_numbering_rules(
    rules: Dict[str, Any],
) -> Dict[str, Optional[Dict[str, Any]]]:
    """Serialize a dict of field_key → NumberingRule for a JSON response."""
    return {
        field_key: serialize_numbering_rule(rule)
        for field_key, rule in rules.items()
    }


# ── Core detection ──

SUPPORTED_DOC_TYPES = frozenset({"quotation", "invoice", "purchase", "receipt"})

# Filename-based doc type detection (fallback when content classifier fails)
_FILENAME_DOC_TYPE_PATTERNS = {
    "invoice": re.compile(r"\bINV(?:OICE)?\b", re.IGNORECASE),
    "quotation": re.compile(r"\bQU?OT(?:ATION|E)?\b", re.IGNORECASE),
    "purchase": re.compile(r"\bP\.?O\.?\b|\bPURCHASE\b", re.IGNORECASE),
    "receipt": re.compile(r"\bREC(?:EIPT|PT)?\b", re.IGNORECASE),
}

_DOC_TYPE_TO_FIELD_KEY = {
    "quotation": "quotation_number",
    "invoice": "invoice_number",
    "purchase": "po_number",
    "receipt": "receipt_number",
}

def _load_job_registry_context() -> str:
    """Load known job type prefixes for the doc-classifier prompt.

    Job type prefixes come from omni-staged.yaml -> job_types; discovered
    pattern files add example job numbers. Returns a prompt section with examples + doc-classifier-
    specific guidance on treating known prefixes as job_ref segments.
    Empty string when no registry data exists.
    """
    # Prefixes come from omni-staged.yaml -> job_types; discovered job lists
    # (workspace setup) only add real examples.
    examples_by_prefix: dict[str, list[str]] = {}
    for p in load_all_patterns()[:20]:
        bucket = examples_by_prefix.setdefault(p.detected_prefix.upper(), [])
        for job in p.jobs[:3]:
            for item in (job.get("job_items") or [])[:2]:
                if item.get("job_no"):
                    bucket.append(item["job_no"])
    entries = []
    for t in job_types().types:
        entry = f'- "{t.prefix}": {t.label} jobs, pattern="{job_types().number_format}"'
        examples = examples_by_prefix.get(t.prefix, [])
        if examples:
            entry += f', examples: {", ".join(examples[:3])}'
        entries.append(entry)

    if not entries:
        return ""

    return (
        "\n\n## Known Job Type Prefixes (from job registry)\n"
        "The following job type prefixes have been registered. "
        "When you see one of these in a document number, classify it as a **job_ref** segment, "
        "NOT a prefix. Different prefixes represent different job types "
        "(e.g. design vs inspection).\n"
        + "\n".join(entries)
        + "\n\nIMPORTANT:\n"
        "- If the document number contains a prefix NOT in this list "
        "(e.g. a new job type), still classify it as job_ref if it appears in the "
        "position where these known prefixes appear.\n"
        "- Document numbers like quotation/invoice numbers often EMBED a job "
        "reference from the registry. For example, if the registry has prefix "
        '"JCP" and the quotation number is "Q-JCP-24-03-1", then "Q" is the '
        "document-type prefix and \"JCP\" is a job_ref segment (from registry), "
        "NOT part of the prefix. The remaining segments (year, sequence, etc.) "
        "follow the job registry pattern structure.\n"
    )


_DOC_TYPE_FIELD_HINTS = {
    "quotation": (
        "Look for the **quotation's own document number** — fields labeled: "
        "Quotation No., Quote No., Quo. No., 報價編號, 報價單號, or similar.\n"
        "IMPORTANT: Ignore any reference fields for OTHER document types "
        "(e.g. Invoice No., P.O. No.) — those are cross-references, not this document's number."
    ),
    "invoice": (
        "Look for the **invoice's own document number** — fields labeled: "
        "Invoice No., Inv. No., 發票號碼, 發票編號, or similar.\n"
        "IMPORTANT: Ignore any reference fields for OTHER document types "
        "(e.g. Quotation No., P.O. No.) — those are cross-references, not this document's number."
    ),
    "purchase": (
        "Look for the **purchase order's own document number** — fields labeled: "
        "P.O. No., Purchase Order No., Order No., 訂單號, 採購單號, or similar.\n"
        "IMPORTANT: Ignore any reference fields for OTHER document types "
        "(e.g. Invoice No., Quotation No.) — those are cross-references, not this document's number."
    ),
    "receipt": (
        "Look for the **receipt's own document number** — fields labeled: "
        "Receipt No., 收據編號, 收據號碼, or similar.\n"
        "IMPORTANT: Receipts often contain reference fields to invoices (e.g. 發票號, Invoice No.) "
        "or other documents. Those are cross-references, NOT the receipt's own number. "
        "Only extract a number if it clearly belongs to the receipt itself.\n"
        "If no receipt-specific number is found, set has_doc_number to false."
    ),
}

# Prefixes that indicate a cross-reference to another doc type (not this doc's own number)
_CROSS_REF_PREFIXES = {
    "receipt": ["INV", "QUO", "PO"],
    "invoice": ["QUO", "PO", "REC"],
    "quotation": ["INV", "PO", "REC"],
    "purchase": ["INV", "QUO", "REC"],
}

_EXTRACT_PROMPT_TEMPLATE = """Extract the document number and company name from this {doc_type} document.

## Document Number
{field_hint}
Return the label and value EXACTLY as written in the document.

Then decompose the document number into a pattern by classifying each segment:

### Segment roles:
- **prefix**: A fixed literal string for the document type that never changes.
  Examples: "Q" (quotation), "INV" (invoice), "PO" (purchase order)
- **job_ref**: A job type code that identifies the category of work. Different job types have
  different codes (e.g. one code for design jobs, another for inspection jobs). This segment
  varies depending on the job type, NOT per individual document.
  IMPORTANT: If a 2-5 letter alphabetic code appears after the doc type prefix, it is almost
  always a job_ref, not a prefix.
- **year**: A year value (2-digit like "25" for 2025, or 4-digit like "2025")
  Hint: 2-digit numbers in range 20-30 that appear after prefix segments are almost always the current year
- **sequence**: An auto-incrementing number (order number, serial number)
  Set padding to the digit count (e.g. "043" has padding=3, "1" has padding=1)
  value MUST be "" (empty) — do NOT put the example number here.
- **revision**: A revision/version number, often preceded by "R", "r", or "V"
  If preceded by a letter like "R", set value="R". Otherwise value="" (empty).
- **custom**: Anything that doesn't fit above categories

IMPORTANT: For year, sequence, revision, and job_ref segments, set value="" (empty string).
The value field is ONLY for literal text in prefix/custom segments. Never put example numbers in value.

### Examples:
- "Q-ENG-25-43-1" → segments:
  prefix "Q" sep "-", job_ref "ENG" sep "-", year (padding=2) sep "-", sequence (padding=2) sep "-", sequence (padding=1)
  pattern: "Q-{{{{job_ref}}}}-{{{{year}}}}-{{{{sequence:2d}}}}-{{{{sequence:1d}}}}"

- "INV-2025-0042" → segments:
  prefix "INV" sep "-", year (padding=4) sep "-", sequence (padding=4)
  pattern: "INV-{{{{year}}}}-{{{{sequence:4d}}}}"

- "PO/25/001-R02" → segments:
  prefix "PO" sep "/", year (padding=2) sep "/", sequence (padding=3) sep "-", revision "R" (padding=2)
  pattern: "PO/{{{{year}}}}/{{{{sequence:3d}}}}-R{{{{revision:2d}}}}"
{job_registry_context}
## Company Name
Find the issuing company (usually at the top, near the logo area).

## Explanation
In the `explanation` field, write 2-3 sentences explaining your understanding of each \
segment's role in the document number. End by asking the user if this breakdown is correct.
If no document number was found for this {doc_type}, explain that no {doc_type}-specific \
number was detected and set has_doc_number to false.
{file_count_hint}
Document text:
{markdown_text}"""

_EXTRACT_PROMPT_XLSX = """Extract the document number and company name from this Excel spreadsheet.

## Source File
Filename: {filename}

## Document Number
The document number may appear in:
1. The **filename** itself (e.g., "INV-ENG-25-01" from "CompanyName-INV-ENG-25-01.xlsx")
2. A table **column header** (e.g., "Invoice No.", "發票號碼")
3. A **cell value** in the first few data rows
4. Common labels: Quotation No., Invoice No., P.O. No., Receipt No., Ref No., or similar

IMPORTANT: If the filename contains a recognizable document number pattern, \
use it as the document number value. The filename is often the most reliable source for xlsx files.

Return the label and value EXACTLY as found.

Then decompose the document number into a pattern by classifying each segment:

### Segment roles:
- **prefix**: A fixed literal string for the document type that never changes.
  Examples: "Q" (quotation), "INV" (invoice), "PO" (purchase order)
- **job_ref**: A job type code that identifies the category of work. Different job types have
  different codes (e.g. one code for design jobs, another for inspection jobs). This segment
  varies depending on the job type, NOT per individual document.
  IMPORTANT: If a 2-5 letter alphabetic code appears after the doc type prefix, it is almost
  always a job_ref, not a prefix.
- **year**: A year value (2-digit like "25" for 2025, or 4-digit like "2025")
  Hint: 2-digit numbers in range 20-30 that appear after prefix segments are almost always the current year
- **sequence**: An auto-incrementing number (order number, serial number)
  Set padding to the digit count (e.g. "043" has padding=3, "1" has padding=1)
  value MUST be "" (empty) — do NOT put the example number here.
- **revision**: A revision/version number, often preceded by "R", "r", or "V"
  If preceded by a letter like "R", set value="R". Otherwise value="" (empty).
- **custom**: Anything that doesn't fit above categories

IMPORTANT: For year, sequence, revision, and job_ref segments, set value="" (empty string).
The value field is ONLY for literal text in prefix/custom segments. Never put example numbers in value.

### Examples:
- "INV-ENG-25-01" → segments:
  prefix "INV" sep "-", job_ref "ENG" sep "-", year (padding=2) sep "-", sequence (padding=2)
  pattern: "INV-{{{{job_ref}}}}-{{{{year}}}}-{{{{sequence:2d}}}}"

- "Q-ENG-25-43-1" → segments:
  prefix "Q" sep "-", job_ref "ENG" sep "-", year (padding=2) sep "-", sequence (padding=2) sep "-", sequence (padding=1)
  pattern: "Q-{{{{job_ref}}}}-{{{{year}}}}-{{{{sequence:2d}}}}-{{{{sequence:1d}}}}"
{job_registry_context}
## Company Name
Look for the company/business name in:
- The filename (e.g., Chinese characters before the document number)
- Column headers or first rows of the spreadsheet data

## Explanation
In the `explanation` field, write 2-3 sentences explaining your understanding of each \
segment's role in the document number. End by asking the user if this breakdown is correct.
{file_count_hint}
Spreadsheet content:
{markdown_text}"""


def _parse_file_to_markdown(temp_path: Path, filename: str) -> str:
    """Parse a file (PDF or XLSX) to markdown text.

    Returns raw markdown string. Raises on failure.
    """
    ext = temp_path.suffix.lower()

    if ext == ".xlsx":
        from feature.document_template_parser.services.xlsx_parser import (
            parse_xlsx_for_template,
        )
        logger.info("Parsing %s with pandas (xlsx)", filename)
        parsed = parse_xlsx_for_template(str(temp_path))
        return parsed["raw_text"]

    # Default: PDF via LlamaParse
    from llama_cloud_services import LlamaParse as LlamaParseClient
    from feature.document_template_parser.services.llama_pdf_parser import LlamaPDFParser

    api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
    if not api_key:
        raise RuntimeError("LLAMA_CLOUD_API_KEY is not configured")

    logger.info("Parsing %s with LlamaParse", filename)
    client = LlamaParseClient(api_key=api_key, result_type="markdown")
    result = client.parse(str(temp_path))

    parser = LlamaPDFParser()
    return parser._coerce_result_to_markdown(result)


def detect_single_file(
    temp_path: Path,
    filename: str,
    user_id: str,
    total_files: int = 1,
) -> Dict[str, Any]:
    """
    Run Stage 1 detection on a single file (PDF or XLSX):
    1. Parse to markdown (LlamaParse for PDF, pandas for XLSX)
    2. Classify doc type
    3. Extract doc number + company name via LLM
    4. Build numbering rules
    5. Suggest template name
    6. Cache job state for Stage 2

    Args:
        total_files: Number of files in the batch. When 1, the LLM explanation
            suggests uploading more files for better pattern understanding.

    Returns dict with job_id, detected_doc_type, numbering, suggested_name.
    Raises on failure.
    """
    from feature.document_template_parser.graph.nodes.classifier import classify_doc_type
    from feature.template_engine.transform.numbering_detector import (
        NumberingRule, NumberSegment, SegmentRole,
    )
    from feature.template_engine.models.template_models import FormField
    from util_services.llm_wrapper import invoke_llm

    raw_markdown = _parse_file_to_markdown(temp_path, filename)
    if not raw_markdown.strip():
        raise ValueError(f"Failed to extract content from {filename}")

    # Layer 1: Content-based classification via the canonical classifier
    # (single source of truth, shared with the pipeline). For xlsx files we
    # scan full content (small files); PDFs use the default scan window.
    is_xlsx = temp_path.suffix.lower() == ".xlsx"
    detected_doc_type = classify_doc_type(
        raw_markdown,
        scan_chars=len(raw_markdown) if is_xlsx else None,
    )

    # Layer 2: If content classifier failed, try filename-based detection
    from shared.constants import DOC_TYPE_PRIORITY
    if detected_doc_type not in SUPPORTED_DOC_TYPES:
        for doc_type in DOC_TYPE_PRIORITY:
            if _FILENAME_DOC_TYPE_PATTERNS[doc_type].search(filename):
                logger.info(
                    "Content classifier returned '%s' for %s; "
                    "filename match → '%s'",
                    detected_doc_type, filename, doc_type,
                )
                detected_doc_type = doc_type
                break

    logger.info("Classified %s as %s", filename, detected_doc_type)

    if detected_doc_type not in SUPPORTED_DOC_TYPES:
        raise ValueError(
            f"Unsupported document type for {filename}: {detected_doc_type}"
        )

    # Extract doc number + company name via LLM
    job_registry_context = _load_job_registry_context()
    file_count_hint = ""
    if total_files == 1:
        file_count_hint = (
            "\nIMPORTANT: Only one file was uploaded. In your explanation, "
            "suggest that uploading additional files of the same document type "
            "(e.g. from different job types or time periods) would help the system "
            "better understand the numbering pattern and distinguish which segments "
            "are fixed vs variable."
        )
    if is_xlsx:
        extract_prompt = _EXTRACT_PROMPT_XLSX.format(
            filename=filename,
            markdown_text=raw_markdown[:3000],
            job_registry_context=job_registry_context,
            file_count_hint=file_count_hint,
        )
    else:
        field_hint = _DOC_TYPE_FIELD_HINTS.get(
            detected_doc_type,
            "Look for fields labeled: Quotation No., Invoice No., P.O. No., Receipt No., Ref No., or similar.",
        )
        extract_prompt = _EXTRACT_PROMPT_TEMPLATE.format(
            doc_type=detected_doc_type,
            field_hint=field_hint,
            markdown_text=raw_markdown[:1500],
            job_registry_context=job_registry_context,
            file_count_hint=file_count_hint,
        )

    extracted_info = invoke_llm(
        prompt=extract_prompt,
        response_model=ExtractedDocInfo,
    )

    # Build numbering rules from LLM-decomposed segments
    numbering_rules: Dict[str, NumberingRule] = {}

    if (
        extracted_info.has_doc_number
        and extracted_info.doc_number_value
        and extracted_info.segments
    ):
        # Guard: discard cross-reference numbers that don't belong to this doc type.
        # e.g. a receipt referencing an invoice number (發票號: INV-xxx) is NOT
        # the receipt's own number — skip numbering detection entirely.
        _prefixes_to_reject = _CROSS_REF_PREFIXES.get(detected_doc_type, [])
        _val_upper = extracted_info.doc_number_value.strip().upper()
        if any(_val_upper.startswith(p) for p in _prefixes_to_reject):
            logger.info(
                "Discarding cross-reference number '%s' (prefix belongs to another doc type, not %s)",
                extracted_info.doc_number_value, detected_doc_type,
            )
            extracted_info.has_doc_number = False

    if (
        extracted_info.has_doc_number
        and extracted_info.doc_number_value
        and extracted_info.segments
    ):
        field_key = _DOC_TYPE_TO_FIELD_KEY.get(
            detected_doc_type, "reference_number",
        )

        segments: List[NumberSegment] = []
        for seg in extracted_info.segments:
            try:
                role = SegmentRole(seg.role)
            except ValueError:
                role = SegmentRole.CUSTOM
            segments.append(NumberSegment(
                role=role,
                value=seg.value,
                padding=seg.padding,
                separator_after=seg.separator_after,
            ))

        has_revision = any(s.role == SegmentRole.REVISION for s in segments)

        rule = NumberingRule(
            segments=segments,
            example_value=extracted_info.doc_number_value,
            doc_number_type=field_key,
            enable_revision=has_revision,
        )
        # Compute format_pattern from segments, not from LLM output
        rule.format_pattern = rule.to_format_string()
        numbering_rules[field_key] = rule

    # Auto-generate a personalized template name
    validated_fields: list[FormField] = []
    if extracted_info.company_name:
        validated_fields.append(FormField(
            key="company_name",
            label="Company Name",
            value=extracted_info.company_name,
        ))

    from feature.template_engine.utils.template_naming import infer_template_name
    suggested_name = infer_template_name(validated_fields, detected_doc_type)

    # Serialize numbering rules for JSON response and cache
    serialized_rules = serialize_all_numbering_rules(numbering_rules)
    for _fk, _rule_dict in serialized_rules.items():
        if _rule_dict is not None:
            _rule_dict["explanation"] = extracted_info.explanation

    # Determine source type from extension
    source_type = "xlsx" if temp_path.suffix.lower() == ".xlsx" else "pdf"

    # Cache the job state for Stage 2
    job_id = str(uuid_mod.uuid4())
    now = time.time()
    NUMBERING_JOBS_CACHE[job_id] = {
        "job_id": job_id,
        "created_at": now,
        "expires_at": now + _NUMBERING_JOB_TTL_SECONDS,
        "source_path": temp_path,
        "source_type": source_type,
        "user_id": user_id,
        "doc_type": detected_doc_type,
        "template_name": suggested_name,
        "original_filename": filename,
        "detected_numbering": serialized_rules,
        "refinement_history": [],
    }

    logger.info(
        "Detection complete: job_id=%s, doc_type=%s, source_type=%s, numbering_fields=%d, name=%s",
        job_id, detected_doc_type, source_type, len(numbering_rules), suggested_name,
    )

    return {
        "job_id": job_id,
        "detected_doc_type": detected_doc_type,
        "detected_numbering": serialized_rules,
        "suggested_template_name": suggested_name,
        "original_filename": filename,
    }
