from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional, Tuple

from flask import Blueprint, request, jsonify, send_file
from shared.constants import DEFAULT_DOC_TYPE, TEMPLATE_STORAGE_DIR, VALID_DOC_TYPES

from feature.template_engine.service import (
    delete_template_usecase,
    autofill_usecase,
)
from api.utils import allowed_file, save_upload_to_temp, cleanup_file, is_valid_uuid

logger = logging.getLogger(__name__)

template_bp = Blueprint("template", __name__, url_prefix="/api")

# ── Two-stage pipeline (detect/refine/complete) moved to feature.batch_upload ──
# Unified endpoints are at /api/upload/*
# See: backend/feature/batch_upload/routes.py


def _get_user_id_from_request(*, source: str) -> Optional[str]:
    """Get user_id from request (frontend should pass Supabase session user.id)."""
    if source == "form":
        return request.form.get("user_id")
    if source == "args":
        return request.args.get("user_id")
    if source == "json":
        body = request.get_json(silent=True) or {}
        return body.get("user_id")
    return None


def _validate_doc_type(doc_type: str) -> Optional[Tuple]:
    """Return a (response, status) tuple if doc_type is invalid, else None."""
    if doc_type not in VALID_DOC_TYPES:
        return jsonify({"error": f"Invalid doc_type: {doc_type}"}), 400
    return None


def _safe_template_path(doc_type: str, filename: str) -> Optional[Path]:
    """Build a path under TEMPLATE_STORAGE_DIR and verify it doesn't escape.

    Returns the resolved Path, or None if the path would escape the storage dir.
    """
    constructed = (TEMPLATE_STORAGE_DIR / doc_type / filename).resolve()
    if not constructed.is_relative_to(TEMPLATE_STORAGE_DIR.resolve()):
        return None
    return constructed


# POST routes
@template_bp.route("/extract/template-v3", methods=["POST"])
def extract_template_v3_route():
    """
    Extract template using V3 pipeline (pipeline.py).

    Form Data:
        - file: PDF file (required)
        - user_id: UUID of the user (required)
        - doc_type: Optional fallback document type
        - template_name: Optional template name
    """
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    filename = file.filename or ""
    if not filename:
        return jsonify({"error": "No file selected"}), 400
    if not allowed_file(filename):
        return jsonify({"error": "Unsupported file type. Allowed: PDF, PNG, JPEG, GIF, WebP, SVG"}), 400

    user_id = _get_user_id_from_request(source="form")
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "A valid user_id (UUID) is required"}), 400

    doc_type = request.form.get("doc_type", DEFAULT_DOC_TYPE)
    template_name = request.form.get("template_name")

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = extract_template_v3(
            pdf_path=temp_path,
            user_id=user_id,
            doc_type=doc_type,
            template_name=template_name,
            original_name=filename,
        )
        return jsonify(payload), status
    except Exception as e:
        return jsonify({"error": f"An unexpected error occurred: {str(e)}"}), 500
    finally:
        if temp_path:
            cleanup_file(temp_path)


# ── Two-stage template pipeline endpoints ─────────────────────────────

@template_bp.route("/extract/template-v3/detect-numbering", methods=["POST"])
def detect_numbering_stage():
    """
    Stage 1: Quick field extraction + numbering detection + template naming.

    Extracts fields from an uploaded PDF, detects document numbering patterns,
    and suggests a personalized template name.  The result is cached so the
    user can review, optionally refine via the /refine-numbering endpoint,
    and then trigger the full pipeline via /complete.

    Form Data:
        - file: PDF file (required)
        - user_id: UUID of the user (required)
        - doc_type: Document type, default 'quotation' (optional)

    Returns:
        JSON with job_id, detected_numbering (dict per field), and
        suggested_template_name.
    """
    _evict_expired_jobs()

    # --- Input validation ---------------------------------------------------
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    filename = file.filename or ""
    if not filename:
        return jsonify({"error": "No file selected"}), 400
    if not allowed_file(filename):
        return jsonify({"error": "Unsupported file type. Allowed: PDF, PNG, JPEG, GIF, WebP, SVG"}), 400

    user_id = _get_user_id_from_request(source="form")
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "A valid user_id (UUID) is required"}), 400

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)

        # --- Quick extraction via LlamaCloud parsing API ---
        from feature.document_template_parser.services.llama_pdf_parser import LlamaPDFParser

        api_key = os.environ.get("LLAMA_CLOUD_API_KEY")
        if not api_key:
            return jsonify({"error": "LLAMA_CLOUD_API_KEY is not configured"}), 500

        parse_errors: List[str] = []
        result: Any = None

        # Prefer modern `llama_cloud` SDK (compatible with llama-cloud>=1.x).
        try:
            from llama_cloud import LlamaCloud

            client = LlamaCloud(api_key=api_key)
            with open(temp_path, "rb") as upload_file:
                result = client.parsing.parse(
                    tier="agentic",
                    version="latest",
                    upload_file=upload_file,
                    expand=["markdown"],
                )
        except Exception as err:
            parse_errors.append(f"llama_cloud parse failed: {err}")

        # Backward-compatible fallback for environments that still use
        # llama-cloud-services + older llama-cloud.
        if result is None:
            try:
                from llama_cloud_services import LlamaParse

                client = LlamaParse(api_key=api_key, result_type="markdown")  # type: ignore[arg-type]
                result = client.parse(str(temp_path))
            except Exception as err:
                parse_errors.append(f"llama_cloud_services parse failed: {err}")

        if result is None:
            raise RuntimeError(
                "Failed to initialize Llama parser SDK. "
                + " | ".join(parse_errors)
            )

        # Extract markdown from result
        parser = LlamaPDFParser()
        raw_markdown = parser._coerce_result_to_markdown(result)
        if not raw_markdown.strip():
            return jsonify({"error": "Failed to extract content from document"}), 400

        # Classify doc type and normalize markdown
        detected_doc_type = parser._classify_doc_type(raw_markdown)

        # Check supported doc types AFTER detection
        SUPPORTED_DOC_TYPES = {"quotation", "invoice", "purchase", "receipt"}
        if detected_doc_type not in SUPPORTED_DOC_TYPES:
            return jsonify({"error": f"Unable to identify the document type. Supported types: {', '.join(sorted(SUPPORTED_DOC_TYPES))}"}), 400

        # --- Extract document number + company name via LLM ---
        from pydantic import BaseModel as PydanticBaseModel, Field as PydanticField
        from util_services.llm_wrapper import invoke_llm
        from feature.template_engine.models.template_models import FormField

        class DocNumberSegment(PydanticBaseModel):
            """A single segment of a document number pattern."""
            role: str = PydanticField(description="One of: prefix, year, sequence, job_ref, revision, custom")
            value: str = PydanticField(default="", description="The literal value for prefix/custom segments (e.g. 'Q', 'INV'). Empty for dynamic segments.")
            padding: int = PydanticField(default=0, description="Zero-padding width for numeric segments (e.g. 2 for '01'-'99'). 0 for non-numeric.")
            separator_after: str = PydanticField(default="", description="The separator character after this segment (e.g. '-', '/', '.'). Empty if none.")

        class ExtractedDocInfo(PydanticBaseModel):
            """Extracted document number and company name from a document."""
            doc_number_label: str = PydanticField(default="", description="The label of the document number field exactly as written")
            doc_number_value: str = PydanticField(default="", description="The document number value exactly as written")
            company_name: str = PydanticField(default="", description="The issuing company/business name")
            has_doc_number: bool = PydanticField(default=False, description="Whether a document number was found")
            format_pattern: str = PydanticField(default="", description="The format pattern string, e.g. 'Q-{job_ref}-{year}-{sequence:2d}-{revision:1d}'")
            segments: list[DocNumberSegment] = PydanticField(default_factory=list, description="Decomposed segments of the document number")
            explanation: str = PydanticField(default="", description="2-3 sentence explanation of each segment's role and the overall pattern")

        # Build doc-type-aware field hint so the LLM looks for the RIGHT number
        _doc_type_field_hints = {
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
        field_hint = _doc_type_field_hints.get(
            detected_doc_type,
            "Look for fields labeled: Quotation No., Invoice No., P.O. No., Receipt No., Ref No., or similar.",
        )

        extract_prompt = f"""Extract the document number and company name from this {detected_doc_type} document.

## Document Number
{field_hint}
Return the label and value EXACTLY as written in the document.

Then decompose the document number into a pattern by classifying each segment:

### Segment roles:
- **prefix**: A fixed literal string that never changes (company code, doc type abbreviation, etc.)
  Examples: "Q", "INV", "PO", "JCP", "ABC"
  IMPORTANT: Multi-part prefixes like "Q-JCP" are TWO prefix segments: "Q" (separator "-") then "JCP" (separator "-")
- **year**: A year value (2-digit like "25" for 2025, or 4-digit like "2025")
  Hint: 2-digit numbers in range 20-30 that appear after prefix segments are almost always the current year
- **sequence**: An auto-incrementing number (order number, serial number)
  Set padding to the digit count (e.g. "043" has padding=3, "1" has padding=1)
- **job_ref**: A project/job reference code that varies per document (contains mixed alpha+digits)
- **revision**: A revision/version number, often preceded by "R" or "r"
- **custom**: Anything that doesn't fit above categories

### Examples:
- "Q-JCP-25-43-1" → segments:
  prefix "Q" sep "-", prefix "JCP" sep "-", year (padding=2) sep "-", sequence (padding=2) sep "-", sequence (padding=1)
  pattern: "Q-JCP-{{year}}-{{sequence:2d}}-{{sequence:1d}}"

- "INV-2025-0042" → segments:
  prefix "INV" sep "-", year (padding=4) sep "-", sequence (padding=4)
  pattern: "INV-{{year}}-{{sequence:4d}}"

- "PO/25/001-R02" → segments:
  prefix "PO" sep "/", year (padding=2) sep "/", sequence (padding=3) sep "-", revision "R" (padding=2)
  pattern: "PO/{{year}}/{{sequence:3d}}-R{{revision:2d}}"

## Company Name
Find the issuing company (usually at the top, near the logo area).

## Explanation
In the `explanation` field, write 2-3 sentences explaining your understanding of each \
segment's role in the document number. End by asking the user if this breakdown is correct.
If no document number was found for this {detected_doc_type}, explain that no {detected_doc_type}-specific \
number was detected and set has_doc_number to false.

Document text:
{raw_markdown[:1500]}"""

        extracted_info = invoke_llm(
            prompt=extract_prompt,
            response_model=ExtractedDocInfo,
        )

        # Build numbering rules from LLM-decomposed segments
        from feature.template_engine.transform.numbering_detector import (
            NumberingRule, NumberSegment, SegmentRole,
        )

        numbering_rules: Dict[str, NumberingRule] = {}

        if extracted_info.has_doc_number and extracted_info.doc_number_value and extracted_info.segments:
            doc_type_to_field_key = {
                "quotation": "quotation_number",
                "invoice": "invoice_number",
                "purchase": "po_number",
                "receipt": "receipt_number",
            }
            field_key = doc_type_to_field_key.get(detected_doc_type, "reference_number")

            # Guard: discard cross-reference numbers that don't belong to this doc type.
            # e.g. a receipt referencing an invoice number (發票號: INV-xxx) is NOT
            # the receipt's own number — skip numbering detection entirely.
            _cross_ref_prefixes = {
                "receipt": ["INV", "QUO", "PO"],
                "invoice": ["QUO", "PO", "REC"],
                "quotation": ["INV", "PO", "REC"],
                "purchase": ["INV", "QUO", "REC"],
            }
            _prefixes_to_reject = _cross_ref_prefixes.get(detected_doc_type, [])
            _val_upper = extracted_info.doc_number_value.strip().upper()
            if any(_val_upper.startswith(p) for p in _prefixes_to_reject):
                logger.info(
                    "Discarding cross-reference number '%s' (prefix matches another doc type, not %s)",
                    extracted_info.doc_number_value, detected_doc_type,
                )
                extracted_info.has_doc_number = False

        if extracted_info.has_doc_number and extracted_info.doc_number_value and extracted_info.segments:
            # Convert LLM segments to NumberSegment models
            segments = []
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
                format_pattern=extracted_info.format_pattern,
            )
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

        # Serialize numbering rules for the JSON response and cache
        serialized_rules = _serialize_all_numbering_rules(numbering_rules)

        # Attach LLM explanation to the serialized rule
        for _fk, _rule_dict in serialized_rules.items():
            if _rule_dict is not None:
                _rule_dict["explanation"] = extracted_info.explanation

        # --- Cache the job state ------------------------------------------------
        job_id = str(uuid_mod.uuid4())
        now = time.time()
        NUMBERING_JOBS_CACHE[job_id] = {
            "job_id": job_id,
            "created_at": now,
            "expires_at": now + _NUMBERING_JOB_TTL_SECONDS,
            "pdf_path": temp_path,
            "user_id": user_id,
            "doc_type": detected_doc_type,
            "template_name": suggested_name,
            "original_filename": filename,
            "detected_numbering": serialized_rules,
            "refinement_history": [],
        }

        logger.info(
            "Stage 1 complete: job_id=%s, fields=%d, numbering_fields=%d, name=%s",
            job_id,
            len(validated_fields),
            len(numbering_rules),
            suggested_name,
        )

        return jsonify({
            "job_id": job_id,
            "detected_numbering": serialized_rules,
            "suggested_template_name": suggested_name,
        }), 200

    except Exception as e:
        # On error, clean up the temp file since nothing is cached.
        if temp_path:
            cleanup_file(temp_path)
        logger.exception("Stage 1 detect-numbering failed")
        return jsonify({"error": f"Detection failed: {str(e)}"}), 500


@template_bp.route("/extract/template-v3/refine-numbering", methods=["POST"])
def refine_numbering():
    """
    Feedback loop: refine a detected numbering pattern using LLM.

    The user provides natural-language feedback about what is wrong with the
    current pattern and the LLM returns a corrected version.  The cache is
    updated so the next call (either another refinement or /complete) sees
    the latest pattern.

    JSON Body:
        - job_id: UUID returned by detect-numbering (required)
        - field_key: Which numbering field to refine (required)
        - feedback: Natural-language description of the issue (required)

    Returns:
        JSON with refined_numbering (dict for the field) and iteration count.
    """
    _evict_expired_jobs()

    body = request.get_json(silent=True) or {}
    job_id = body.get("job_id")
    field_key = body.get("field_key")
    feedback = body.get("feedback")

    if not job_id:
        return jsonify({"error": "job_id is required"}), 400
    if not feedback or not feedback.strip():
        return jsonify({"error": "feedback is required"}), 400

    job = NUMBERING_JOBS_CACHE.get(job_id)
    if not job:
        return jsonify({"error": "Job expired or not found"}), 404

    # Resolve which numbering field to refine
    all_numbering = job.get("detected_numbering", {})
    if not all_numbering:
        return jsonify({"error": "No numbering patterns detected for this job"}), 400

    # If field_key is not provided and there is exactly one detected field,
    # default to that field for convenience.
    if not field_key:
        if len(all_numbering) == 1:
            field_key = next(iter(all_numbering))
        else:
            return jsonify({
                "error": "field_key is required when multiple numbering fields exist",
                "available_fields": list(all_numbering.keys()),
            }), 400

    current_numbering = all_numbering.get(field_key)
    if not current_numbering:
        return jsonify({
            "error": f"No numbering detected for field '{field_key}'",
            "available_fields": list(all_numbering.keys()),
        }), 404

    # Guard against excessive iterations
    from feature.template_engine.prompts.numbering_refinement import MAX_REFINEMENT_ITERATIONS
    history: List[Dict[str, Any]] = job.get("refinement_history", [])
    if len(history) >= MAX_REFINEMENT_ITERATIONS:
        return jsonify({
            "error": f"Maximum refinement iterations ({MAX_REFINEMENT_ITERATIONS}) reached. "
                     "Please edit the pattern manually.",
            "iteration": len(history),
        }), 429

    try:
        from feature.template_engine.prompts.numbering_refinement import refine_numbering_pattern

        example_value = current_numbering.get("example_value", "")
        current_pattern = current_numbering.get("format_pattern", "")

        refined = refine_numbering_pattern(
            example_value=example_value,
            current_pattern=current_pattern,
            current_segments=current_numbering.get("segments", []),
            user_feedback=feedback.strip(),
            refinement_history=history,
        )

        # Update cache with all fields from the structured response
        current_numbering["format_pattern"] = refined.format_pattern
        current_numbering["segments"] = [seg.model_dump() for seg in refined.segments]
        current_numbering["explanation"] = refined.explanation
        history.append({
            "field_key": field_key,
            "feedback": feedback.strip(),
            "pattern": refined.format_pattern,
            "explanation": refined.explanation,
            "segments": [seg.model_dump() for seg in refined.segments],
            "timestamp": time.time(),
        })
        job["refinement_history"] = history

        logger.info(
            "Refinement #%d for job=%s field=%s: %s -> %s",
            len(history),
            job_id,
            field_key,
            current_pattern,
            refined.format_pattern,
        )

        return jsonify({
            "refined_numbering": current_numbering,
            "iteration": len(history),
        }), 200

    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except RuntimeError as e:
        logger.exception("LLM refinement failed for job=%s", job_id)
        return jsonify({"error": str(e)}), 502
    except Exception as e:
        logger.exception("Unexpected error during refinement for job=%s", job_id)
        return jsonify({"error": f"Refinement failed: {str(e)}"}), 500


@template_bp.route("/extract/template-v3/complete", methods=["POST"])
def complete_template_with_confirmed_pattern():
    """
    Stage 2: Start the full V3 pipeline in a background thread.

    Returns immediately with a job_id (HTTP 202). The frontend polls
    GET /api/templates/jobs/{job_id} for status updates.

    JSON Body:
        - job_id: UUID from detect-numbering (required)
        - template_name: Confirmed template name (required)
        - numbering: Dict of field_key -> confirmed numbering rule (optional;
          if omitted, the detected/refined patterns from Stage 1 are used)

    Returns:
        JSON with job_id and status "pending" (HTTP 202).
    """
    _evict_expired_jobs()

    body = request.get_json(silent=True) or {}
    job_id = body.get("job_id")
    confirmed_name = body.get("template_name")
    confirmed_numbering = body.get("numbering")

    if not job_id:
        return jsonify({"error": "job_id is required"}), 400
    if not confirmed_name or not confirmed_name.strip():
        return jsonify({"error": "template_name is required"}), 400

    # Pop the job from cache so it cannot be completed twice.
    job = NUMBERING_JOBS_CACHE.pop(job_id, None)
    if not job:
        return jsonify({"error": "Job expired or not found"}), 404

    pdf_path_raw = job.get("pdf_path")
    pdf_path = Path(pdf_path_raw) if isinstance(pdf_path_raw, str) else pdf_path_raw

    if not pdf_path:
        return jsonify({"error": "Cached PDF path is missing"}), 500

    try:
        # Determine which numbering rules to pass to the pipeline.
        # Prefer explicitly confirmed numbering from the request body;
        # fall back to whatever was detected/refined during Stage 1.
        override_rules = confirmed_numbering or job.get("detected_numbering")

        payload, status = extract_template_v3(
            pdf_path=pdf_path,
            user_id=job["user_id"],
            doc_type=job.get("doc_type", DEFAULT_DOC_TYPE),
            template_name=confirmed_name.strip(),
            original_name=job.get("original_filename"),
            override_numbering_rules=override_rules,
        )

        logger.info(
            "Stage 2 started: job_id=%s, template_name=%s, status=%d",
            payload.get("job_id", job_id),
            confirmed_name,
            status,
        )

        return jsonify(payload), status

    except Exception as e:
        logger.exception("Stage 2 pipeline failed for job=%s", job_id)
        return jsonify({"error": f"Pipeline failed: {str(e)}"}), 500
    finally:
        cleanup_file(pdf_path)


@template_bp.route("/extract/template-v3/confirm-save", methods=["POST"])
def confirm_save_template():
    """
    Save a user-reviewed template to permanent storage.

    Called after the user previews the pipeline output and clicks
    "Save to Library." The JSX and schema are sent from the frontend
    (received earlier from the /complete endpoint).

    JSON Body:
        - jsx: The JSX source code (required)
        - schema: The props schema dict (optional)
        - doc_type: Document type (required)
        - template_name: Filename stem for storage (required)
    """
    import json as _json

    body = request.get_json(silent=True) or {}
    jsx = body.get("jsx")
    schema = body.get("schema")
    doc_type = body.get("doc_type", DEFAULT_DOC_TYPE)
    template_name = body.get("template_name")

    if not jsx or not template_name:
        return jsonify({"error": "jsx and template_name are required"}), 400

    if doc_type not in VALID_DOC_TYPES:
        return jsonify({"error": f"Invalid doc_type: {doc_type}"}), 400

    storage_dir = TEMPLATE_STORAGE_DIR / doc_type
    storage_dir.mkdir(parents=True, exist_ok=True)

    # Write JSX
    jsx_path = storage_dir / f"{template_name}.jsx"
    jsx_path.write_text(jsx, encoding="utf-8")

    # Write schema alongside JSX
    if schema:
        schema_path = storage_dir / f"{template_name}_schema.json"
        schema_path.write_text(
            _json.dumps(schema, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    logger.info(
        "Template saved: %s/%s.jsx (%d bytes)",
        doc_type, template_name, len(jsx),
    )

    return jsonify({
        "success": True,
        "jsx_path": str(jsx_path),
        "doc_type": doc_type,
    }), 201


@template_bp.route("/autofill", methods=["POST"])
def autofill_template():
    """
    Extract data from a document and fill a template.

    Uses taxonomy-based routing to find the appropriate template:
    1. If template_id is provided, uses that specific template
    2. Otherwise, finds a template matching (user_id, doc_type)

    Form Data:
        - file: PDF or image file (PNG, JPEG, etc.) to extract data from (required)
        - user_id: UUID of the user (required)
        - doc_type: Document type, default 'quotation' (optional)
        - template_id: Specific template to use (optional)

    Returns:
        JSON with filled template and extracted data
    """
    # Validate file
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    filename = file.filename or ""

    if not filename:
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(filename):
        return jsonify({"error": "Unsupported file type. Allowed: PDF, PNG, JPEG, GIF, WebP, SVG"}), 400

    # Get required parameters
    user_id = _get_user_id_from_request(source="form")
    if not user_id or not is_valid_uuid(user_id):
        return jsonify({"error": "A valid user_id (UUID) is required"}), 400

    # Get optional parameters
    doc_type = request.form.get("doc_type", DEFAULT_DOC_TYPE)
    template_id = request.form.get("template_id")

    temp_path = None
    try:
        temp_path = save_upload_to_temp(file)
        payload, status = autofill_usecase(
            pdf_path=temp_path,
            user_id=user_id,
            doc_type=doc_type,
            template_id=template_id,
        )
        return jsonify(payload), status
    finally:
        if temp_path:
            cleanup_file(temp_path)


# ── GET routes ─────────────────────────────────────────────────


@template_bp.route("/templates", methods=["GET"])
def get_templates():
    """
    List .jsx templates from local template_storage/.

    Query Parameters:
        - doc_type: Filter by document type (default: quotation)
    """
    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err
    storage_dir = TEMPLATE_STORAGE_DIR / doc_type

    templates_dict = {}
    if storage_dir.is_dir():
        for f in sorted(storage_dir.iterdir()):
            if f.is_file() and f.suffix in (".jsx", ".html"):
                if f.stem not in templates_dict:
                    templates_dict[f.stem] = {
                        "id": f.stem,
                        "name": f.stem,
                        "doc_type": doc_type,
                        "size": f.stat().st_size,
                    }
                if f.suffix == ".jsx":
                    templates_dict[f.stem]["jsx_path"] = f.name
                elif f.suffix == ".html":
                    templates_dict[f.stem]["html_path"] = f.name

    templates = list(templates_dict.values())

    return jsonify({"templates": templates}), 200


@template_bp.route("/templates/<path:template_name>/jsx", methods=["GET"])
def get_template_jsx(template_name: str):
    """
    Serve a single .jsx template file content.

    Query Parameters:
        - doc_type: document type folder (default: quotation)
    """
    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    jsx_path = _safe_template_path(doc_type, f"{template_name}.jsx")
    if jsx_path is None:
        return jsonify({"error": "Invalid template name"}), 400

    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    return send_file(jsx_path, mimetype="text/jsx; charset=utf-8")


@template_bp.route("/templates/<path:template_name>/preview", methods=["GET"])
def get_template_preview(template_name: str):
    """
    Return JSX + schema + layout adjustments for a template.

    Provides all data needed to render the preview panel, surviving page refreshes.

    Query Parameters:
        - doc_type: document type folder (default: quotation)

    Returns:
        JSON with jsx, schema, layout_adjustments, doc_type, template_name
    """
    import json as _json

    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    jsx_text = None
    jsx_path = _safe_template_path(doc_type, f"{template_name}.jsx")
    if jsx_path and jsx_path.is_file():
        jsx_text = jsx_path.read_text(encoding="utf-8")

    html_text = None
    html_path = _safe_template_path(doc_type, f"{template_name}.html")
    if html_path and html_path.is_file():
        html_text = html_path.read_text(encoding="utf-8")
        
    if not jsx_text and html_text:
        # Try to extract JSX from the HTML file's Template component
        import re
        template_match = re.search(r'(const Template = \(\{\s*props,\s*setProps\s*\}\) => \{.*?\n\};)', html_text, re.DOTALL)
        if template_match:
            jsx_text = template_match.group(1).strip()
            # Also save it as .jsx so we don't have to extract it next time
            if jsx_path:
                jsx_path.write_text(jsx_text, encoding="utf-8")

    if not jsx_text and not html_text:
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    schema = {}
    schema_path = _safe_template_path(doc_type, f"{template_name}_schema.json")
    if schema_path is not None and schema_path.is_file():
        try:
            schema = _json.loads(schema_path.read_text(encoding="utf-8"))
        except Exception:
            logger.warning("Failed to parse schema for %s/%s", doc_type, template_name)

    adjustments = {}
    adj_path = _safe_template_path(doc_type, f"{template_name}.adjustments.json")
    if adj_path is not None and adj_path.is_file():
        try:
            adjustments = _json.loads(adj_path.read_text(encoding="utf-8"))
        except Exception:
            logger.warning("Failed to parse adjustments for %s/%s", doc_type, template_name)

    return jsonify({
        "jsx": jsx_text,
        "layout_html": html_text,
        "schema": schema,
        "layout_adjustments": adjustments,
        "doc_type": doc_type,
        "template_name": template_name,
    })


# ── PUT routes ─────────────────────────────────────────────────


@template_bp.route("/templates/<path:template_name>/layout-adjustments", methods=["PUT"])
def update_layout_adjustments(template_name: str):
    """
    Persist layout adjustments for a template.

    JSON Body:
        - adjustments: dict of {element_id: {dx: number, dy: number}}

    Query Parameters:
        - doc_type: document type folder (default: quotation)
    """
    import json as _json

    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    # Verify the template exists
    jsx_path = _safe_template_path(doc_type, f"{template_name}.jsx")
    if jsx_path is None:
        return jsonify({"error": "Invalid template name"}), 400
    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    body = request.get_json(silent=True) or {}
    adjustments = body.get("adjustments", {})

    adj_path = _safe_template_path(doc_type, f"{template_name}.adjustments.json")
    if adj_path is None:
        return jsonify({"error": "Invalid template name"}), 400

    if not adjustments:
        # Empty adjustments → remove the file
        if adj_path.is_file():
            adj_path.unlink()
    else:
        adj_path.write_text(
            _json.dumps(adjustments, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return jsonify({"success": True})


@template_bp.route("/templates/<path:template_name>/schema-defaults", methods=["PUT"])
def update_schema_defaults(template_name: str):
    """
    Update default values in a template's schema.

    JSON Body:
        - defaults: dict of {field_name: new_default_value}

    Query Parameters:
        - doc_type: document type folder (default: quotation)
    """
    import json as _json

    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    # Verify the template exists
    jsx_path = _safe_template_path(doc_type, f"{template_name}.jsx")
    if jsx_path is None:
        return jsonify({"error": "Invalid template name"}), 400
    if not jsx_path.is_file():
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    schema_path = _safe_template_path(doc_type, f"{template_name}_schema.json")
    if schema_path is None or not schema_path.is_file():
        return jsonify({"error": "Schema file not found"}), 404

    body = request.get_json(silent=True) or {}
    new_defaults = body.get("defaults", {})

    if not isinstance(new_defaults, dict):
        return jsonify({"error": "defaults must be an object"}), 400

    try:
        # Load existing schema
        schema = _json.loads(schema_path.read_text(encoding="utf-8"))

        if "properties" not in schema:
            return jsonify({"error": "Invalid schema format"}), 400

        # Update only the default values
        updated_count = 0
        for field_name, new_value in new_defaults.items():
            if field_name in schema["properties"]:
                schema["properties"][field_name]["default"] = new_value
                updated_count += 1

        # Write back to file
        schema_path.write_text(
            _json.dumps(schema, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        logger.info(
            "Updated %d schema defaults for template %s/%s",
            updated_count,
            doc_type,
            template_name,
        )

        return jsonify({
            "success": True,
            "updated_count": updated_count,
        })

    except Exception as e:
        logger.exception("Failed to update schema defaults")
        return jsonify({"error": f"Failed to update schema: {str(e)}"}), 500


# ── DELETE routes ─────────────────────────────────────────────────


@template_bp.route("/templates/<path:template_name>", methods=["DELETE"])
def remove_template(template_name: str):
    """
    Delete a template from storage (both file-based and database).

    Query Parameters:
        - doc_type: document type folder (default: quotation)
        - user_id: UUID of the user (optional for file-based, required for database)
    """
    doc_type = request.args.get("doc_type", DEFAULT_DOC_TYPE)
    err = _validate_doc_type(doc_type)
    if err:
        return err

    # Try to delete from database first (if template_name is a UUID)
    if is_valid_uuid(template_name):
        try:
            user_id = _get_user_id_from_request(source="args")
            if user_id and is_valid_uuid(user_id):
                # Call the service layer to delete from database + OneDrive
                delete_template_usecase(template_id=template_name)
                return jsonify({"success": True, "source": "database"}), 200
        except Exception as e:
            logger.warning("Database deletion failed for %s, falling back to file: %s", template_name, e)

    # Fallback: delete from local filesystem (legacy file-based templates)
    if _safe_template_path(doc_type, f"{template_name}.jsx") is None:
        return jsonify({"error": "Invalid template name"}), 400

    primary_suffixes = (".jsx", ".html")
    companion_suffixes = ("_schema.json", ".adjustments.json")

    removed: list[str] = []
    for suffix in primary_suffixes + companion_suffixes:
        path = _safe_template_path(doc_type, f"{template_name}{suffix}")
        if path is not None and path.is_file():
            path.unlink()
            removed.append(path.name)

    if not removed:
        return jsonify({"error": f"Template not found: {template_name}"}), 404

    logger.info(
        "Removed file-based template %s/%s: %s",
        doc_type,
        template_name,
        ", ".join(removed),
    )
    return jsonify({"success": True, "source": "filesystem", "removed": removed}), 200


# ── Field configuration routes ─────────────────────────────────────


@template_bp.route("/templates/<doc_type>/fields", methods=["GET"])
def get_template_fields(doc_type: str):
    """
    Return all fields from the template schema with their source & rules config.

    Used by the frontend Template Field Configuration UI.
    """
    from api.services.template_field_config_service import get_field_config

    if doc_type not in VALID_DOC_TYPES:
        return jsonify({"error": f"Invalid doc_type: {doc_type}"}), 400

    payload, status = get_field_config(doc_type)
    return jsonify(payload), status


@template_bp.route("/templates/<doc_type>/fields", methods=["PUT"])
def update_template_fields(doc_type: str):
    """
    Update source & rules config for template fields.

    JSON Body:
        {
          "fields": {
            "customer_name": { "source": "user" },
            "date": { "source": "backend" },
            ...
          }
        }
    """
    from api.services.template_field_config_service import update_field_config

    if doc_type not in VALID_DOC_TYPES:
        return jsonify({"error": f"Invalid doc_type: {doc_type}"}), 400

    body = request.get_json(silent=True) or {}
    fields = body.get("fields")

    if not fields or not isinstance(fields, dict):
        return jsonify({"error": "Request body must contain a 'fields' object"}), 400

    payload, status = update_field_config(doc_type, fields)
    return jsonify(payload), status


# ── Job polling routes ─────────────────────────────────────────────


@template_bp.route("/templates/jobs/<job_id>", methods=["GET"])
def get_job_status(job_id: str):
    """Poll job status for V3 pipeline progress."""
    from feature.document_template_parser.services.job_manager import job_manager

    record = job_manager.get_job(job_id)
    if not record:
        return jsonify({"error": f"Job {job_id} not found"}), 404

    return jsonify({
        "job_id": record.job_id,
        "status": record.status.value,
        "current_step": record.current_step,
        "error": record.error,
    }), 200


@template_bp.route("/templates/jobs/<job_id>/result", methods=["GET"])
def get_job_result(job_id: str):
    """Fetch final JSX + schema after pipeline completes."""
    from feature.document_template_parser.services.job_manager import job_manager

    record = job_manager.get_job(job_id)
    if not record:
        return jsonify({"error": f"Job {job_id} not found"}), 404

    if record.status.value not in ("completed", "failed"):
        return jsonify({"error": f"Job still {record.status.value}"}), 202

    return jsonify({
        "job_id": record.job_id,
        "status": record.status.value,
        "jsx": record.result_jsx,
        "schema": record.result_schema,
        "doc_type": record.doc_type,
        "error": record.error,
    }), 200


# ── Dev: E2E test artifact preview ──────────────────────────────

_E2E_DIR = Path(__file__).resolve().parents[3] / "tests" / "template_v3" / "E2E_test"

_E2E_STEP_FILES = {
    "7":   ("7_templatize",     "template.jsx",  "props_schema.json"),
    "8":   ("8_final_output",   "template.jsx",  "props_schema.json"),
}


@template_bp.route("/dev/e2e-steps", methods=["GET"])
def dev_e2e_steps():
    """List available E2E test steps with their artifacts."""
    import json as _json

    steps = []
    for key, (folder, jsx_file, schema_file) in _E2E_STEP_FILES.items():
        d = _E2E_DIR / folder
        jsx_path = d / jsx_file
        schema_path = d / schema_file
        steps.append({
            "step": key,
            "folder": folder,
            "has_jsx": jsx_path.exists(),
            "has_schema": schema_path.exists(),
            "jsx_size": jsx_path.stat().st_size if jsx_path.exists() else 0,
        })

    # Also include reference image info
    ref_png = _E2E_DIR / "0_preprocess" / "reference.png"

    return jsonify({
        "steps": steps,
        "has_reference": ref_png.exists(),
        "e2e_dir": str(_E2E_DIR),
    })


@template_bp.route("/dev/e2e-jsx/<step>", methods=["GET"])
def dev_e2e_jsx(step: str):
    """Serve JSX from an E2E test step folder."""
    if step not in _E2E_STEP_FILES:
        return jsonify({"error": f"Unknown step '{step}'. Valid: {list(_E2E_STEP_FILES.keys())}"}), 404

    folder, jsx_file, _ = _E2E_STEP_FILES[step]
    jsx_path = _E2E_DIR / folder / jsx_file

    if not jsx_path.exists():
        return jsonify({"error": f"No JSX found at {jsx_path}"}), 404

    return jsx_path.read_text(encoding="utf-8"), 200, {"Content-Type": "text/plain; charset=utf-8"}


@template_bp.route("/dev/e2e-schema/<step>", methods=["GET"])
def dev_e2e_schema(step: str):
    """Serve props_schema.json from an E2E test step folder."""
    import json as _json

    if step not in _E2E_STEP_FILES:
        return jsonify({"error": f"Unknown step '{step}'"}), 404

    folder, _, schema_file = _E2E_STEP_FILES[step]
    schema_path = _E2E_DIR / folder / schema_file

    if not schema_path.exists():
        return jsonify({"error": f"No schema found at {schema_path}"}), 404

    return jsonify(_json.loads(schema_path.read_text(encoding="utf-8")))


@template_bp.route("/dev/e2e-reference", methods=["GET"])
def dev_e2e_reference():
    """Serve the reference PNG from E2E test preprocessing."""
    ref_png = _E2E_DIR / "0_preprocess" / "reference.png"
    if not ref_png.exists():
        return jsonify({"error": "No reference image found"}), 404
    return send_file(str(ref_png), mimetype="image/png")
