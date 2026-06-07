"""
Template Aggregator — combines knowledge from multiple template schemas
into a single learned profile (_learned.json) per doc_type.

After each pipeline run, this service scans all *_schema.json files in
template_storage/{doc_type}/ and produces a unified profile that tells
the finance agent:
  - Which fields are required (present in ALL templates)
  - Which fields are optional (present in some)
  - What the company's stable defaults are (address, phone, signer)
  - What the numbering pattern is
  - What the confirmed item table columns are
  - Which currency is used
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from feature.template_engine.transform.numbering_detector import (
    NumberingRule,
    SegmentRole,
    _decompose_value,
)

from shared.constants import (
    TEMPLATE_STORAGE_DIR,
    LEARNED_PROFILE_FILENAME,
    SKIP_PROPS,
)

logger = logging.getLogger(__name__)

# Fields that are UI-only and should be excluded from learned profile
_SKIP_FIELDS = SKIP_PROPS | {"setProps"}

# Per-doc_type locks to prevent concurrent aggregation writes
_aggregation_locks: Dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _get_aggregation_lock(doc_type: str) -> threading.Lock:
    with _locks_guard:
        return _aggregation_locks.setdefault(doc_type, threading.Lock())


def aggregate_schemas(doc_type: str) -> Optional[Dict[str, Any]]:
    """
    Read all *_schema.json in template_storage/{doc_type}/ and generate
    _learned.json — a combined knowledge profile for the finance agent.

    Returns the learned profile dict, or None if no schemas found.
    Thread-safe: uses per-doc_type lock to prevent concurrent writes.
    """
    lock = _get_aggregation_lock(doc_type)
    with lock:
        return _aggregate_schemas_unlocked(doc_type)


def _aggregate_schemas_unlocked(doc_type: str) -> Optional[Dict[str, Any]]:
    """Inner implementation without locking."""
    logger.info("[AGGREGATION START] doc_type=%s", doc_type)

    storage_dir = TEMPLATE_STORAGE_DIR / doc_type
    if not storage_dir.is_dir():
        logger.warning("Storage directory does not exist: %s", storage_dir)
        return None

    # Collect schema files (exclude _learned.json itself)
    schema_files = sorted(
        f for f in storage_dir.glob("*_schema.json")
        if f.name != LEARNED_PROFILE_FILENAME
    )

    if not schema_files:
        logger.info("No schema files found in %s", storage_dir)
        return None

    logger.info("Found %d schema file(s) to aggregate", len(schema_files))

    # ── Phase 1: Load all schemas ──
    templates: Dict[str, Dict[str, Any]] = {}
    for schema_path in schema_files:
        try:
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("Skipping corrupted schema: %s (%s)", schema_path.name, e)
            continue

        template_name = schema_path.stem.replace("_schema", "")
        jsx_path = storage_dir / f"{template_name}.jsx"
        jsx_exists = jsx_path.is_file()
        is_active = schema.get("x-active", False)
        field_count = len(schema.get("properties", {}))

        templates[template_name] = {
            "schema": schema,
            "schema_file": schema_path.name,
            "jsx_file": f"{template_name}.jsx",
            "jsx_exists": jsx_exists,
            "is_active": is_active,
        }

        logger.info(
            "  [LOADED] %s — %d fields, active=%s, jsx=%s",
            template_name, field_count, is_active, "found" if jsx_exists else "MISSING",
        )
        if not jsx_exists:
            logger.warning("  JSX file missing for template: %s.jsx", template_name)

    if not templates:
        logger.warning("All schema files were corrupted — no templates loaded")
        return None

    template_count = len(templates)

    # ── Phase 2: Classify fields across all schemas ──
    field_presence: Dict[str, set] = defaultdict(set)
    field_types: Dict[str, Counter] = defaultdict(Counter)
    field_defaults: Dict[str, List[Tuple[Any, str]]] = defaultdict(list)
    field_sources: Dict[str, Counter] = defaultdict(Counter)

    for tname, tdata in templates.items():
        props = tdata["schema"].get("properties", {})
        for key, prop_def in props.items():
            if key in _SKIP_FIELDS:
                continue
            field_presence[key].add(tname)
            field_types[key][prop_def.get("type", "string")] += 1
            field_sources[key][prop_def.get("source", "user")] += 1
            default = prop_def.get("default")
            if default is not None:
                field_defaults[key].append((default, tname))

    required_fields: Dict[str, Any] = {}
    optional_fields: Dict[str, Any] = {}

    for key in sorted(field_presence.keys()):
        presence_count = len(field_presence[key])
        type_counter = field_types[key]
        majority_type = type_counter.most_common(1)[0][0]

        entry = {
            "type": majority_type,
            "seen_in": f"{presence_count}/{template_count}",
        }

        # Warn on type conflicts
        if len(type_counter) > 1:
            logger.warning(
                "  [TYPE CONFLICT] field=%s — types: %s (using majority: %s)",
                key, dict(type_counter), majority_type,
            )

        if presence_count == template_count:
            required_fields[key] = entry
            logger.debug("  [FIELD] %s → REQUIRED (%s, %s)", key, majority_type, entry["seen_in"])
        else:
            optional_fields[key] = entry
            logger.debug("  [FIELD] %s → OPTIONAL (%s, %s)", key, majority_type, entry["seen_in"])

    logger.info(
        "[FIELDS] %d unique fields — %d required, %d optional",
        len(field_presence), len(required_fields), len(optional_fields),
    )

    # ── Phase 3: Extract company defaults ──
    company_defaults = _extract_company_defaults(field_defaults, templates, template_count)

    # ── Phase 4: Extract numbering patterns ──
    numbering = _extract_numbering(field_defaults, template_count)

    # ── Phase 5: Merge item table columns ──
    item_columns = _merge_item_columns(templates)

    # ── Phase 6: Detect currency from JSX ──
    currency = _detect_currency(templates, storage_dir)

    # ── Phase 7: Find active template ──
    active_template = None
    active_source = "fallback (first found)"
    for tname, tdata in templates.items():
        if tdata["is_active"]:
            active_template = tname
            active_source = "x-active flag"
            break
    if not active_template:
        active_template = next(iter(templates))

    logger.info("[ACTIVE TEMPLATE] %s (via %s)", active_template, active_source)

    # ── Phase 8: Determine confidence level ──
    if template_count >= 3:
        confidence = "high"
    elif template_count >= 2:
        confidence = "medium"
    else:
        confidence = "low"

    # Build learned profile
    learned = {
        "version": 1,
        "doc_type": doc_type,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sample_count": template_count,
        "confidence": confidence,
        "active_template": active_template,
        "fields": {
            "required": required_fields,
            "optional": optional_fields,
        },
        "company_defaults": company_defaults,
        "numbering": numbering,
        "item_columns": item_columns,
        "currency": currency,
        "sources": [
            {"name": tname, "schema_file": tdata["schema_file"]}
            for tname, tdata in templates.items()
        ],
    }

    # ── Aggregation summary ──
    defaults_consistent = all(
        not d.get("has_variants") for d in company_defaults.values()
    )
    numbering_desc = "none"
    if numbering:
        pat = numbering["pattern"]
        cons = "consistent" if numbering.get("consistent") else "INCONSISTENT"
        numbering_desc = f"{pat} ({cons}, {numbering['confidence']})"

    logger.info(
        "[AGGREGATION SUMMARY] doc_type=%s\n"
        "  Templates:        %d (active: \"%s\")\n"
        "  Confidence:       %s (%d samples)\n"
        "  Fields:           %d required, %d optional\n"
        "  Company defaults: %d (%s)\n"
        "  Numbering:        %s\n"
        "  Item columns:     %d confirmed, %d sometimes\n"
        "  Currency:         %s",
        doc_type,
        template_count, active_template,
        confidence, template_count,
        len(required_fields), len(optional_fields),
        len(company_defaults), "all consistent" if defaults_consistent else "HAS VARIANTS",
        numbering_desc,
        len(item_columns.get("confirmed", [])), len(item_columns.get("sometimes", [])),
        currency or "not detected",
    )

    # ── Atomic write ──
    output_path = storage_dir / LEARNED_PROFILE_FILENAME
    tmp_path = output_path.with_suffix(".json.tmp")
    try:
        tmp_path.write_text(
            json.dumps(learned, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(str(tmp_path), str(output_path))
        logger.info("[WRITE] %s written successfully", output_path.name)
    except OSError as e:
        logger.error("Failed to write %s: %s", output_path, e)
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        return learned  # Return in-memory even if write failed

    return learned


def _extract_company_defaults(
    field_defaults: Dict[str, List[Tuple[Any, str]]],
    templates: Dict[str, Dict[str, Any]],
    template_count: int,
) -> Dict[str, Any]:
    """
    Extract fields where source=default and value is a concrete
    (non-placeholder) string. These are stable company info.
    """
    defaults: Dict[str, Any] = {}

    for key, entries in field_defaults.items():
        concrete_values = []
        for value, tname in entries:
            schema_props = templates[tname]["schema"].get("properties", {})
            prop_def = schema_props.get(key, {})
            if prop_def.get("source") not in ("constant", "boilerplate", "default"):
                continue
            if isinstance(value, str) and value.startswith("{{") and value.endswith("}}"):
                continue  # Skip placeholders
            concrete_values.append((value, tname))

        if not concrete_values:
            continue

        unique_values = set(v for v, _ in concrete_values)
        source_count = len(concrete_values)

        if len(unique_values) == 1:
            val = concrete_values[0][0]
            truncated = val[:60] + "..." if isinstance(val, str) and len(val) > 60 else val
            defaults[key] = {
                "value": concrete_values[0][0],
                "confidence": f"{source_count}/{template_count}",
            }
            logger.info(
                "  [COMPANY DEFAULT] %s = \"%s\" (confidence: %d/%d)",
                key, truncated, source_count, template_count,
            )
        else:
            # Multiple different values — use majority vote
            value_counter = Counter(v for v, _ in concrete_values)
            majority_value = value_counter.most_common(1)[0][0]
            defaults[key] = {
                "value": majority_value,
                "confidence": f"{source_count}/{template_count}",
                "has_variants": True,
            }
            logger.warning(
                "  [COMPANY DEFAULT CONFLICT] %s — %d different values across templates, using majority: \"%s\"",
                key, len(unique_values), str(majority_value)[:60],
            )

    return defaults


def _extract_numbering(
    field_defaults: Dict[str, List[Tuple[Any, str]]],
    template_count: int,
) -> Optional[Dict[str, Any]]:
    """
    Find numbering patterns from fields like quotation_number, invoice_number.
    These contain {year}, {sequence}, {job_ref} etc.
    """
    numbering_pattern_re = re.compile(r"\{(year|sequence|job_ref|month|item|job)")

    for key, entries in field_defaults.items():
        if not key.endswith("_number") and not key.endswith("_no"):
            continue

        patterns = []
        for value, tname in entries:
            if isinstance(value, str) and numbering_pattern_re.search(value):
                patterns.append((value, tname))

        if not patterns:
            continue

        unique_patterns = set(v for v, _ in patterns)
        source_count = len(patterns)
        consistent = len(unique_patterns) == 1

        result = {
            "field": key,
            "pattern": patterns[0][0],  # Use first seen pattern
            "confidence": f"{source_count}/{template_count}",
            "consistent": consistent,
        }

        if consistent:
            logger.info(
                "  [NUMBERING] field=%s, pattern=\"%s\" (consistent, %d/%d)",
                key, patterns[0][0], source_count, template_count,
            )
        else:
            logger.warning(
                "  [NUMBERING INCONSISTENT] field=%s — %d different patterns: %s",
                key, len(unique_patterns), list(unique_patterns),
            )

        return result

    # Fallback: infer numbering pattern from literal values using
    # the numbering detector's decomposition logic.
    for key, entries in field_defaults.items():
        if not key.endswith("_number") and not key.endswith("_no"):
            continue

        for value, tname in entries:
            if not isinstance(value, str) or not value.strip():
                continue
            # Skip values that are already placeholders
            if value.startswith("{{") and value.endswith("}}"):
                continue

            segments = _decompose_value(value)
            if not segments:
                continue

            # Reject if ALL segments are CUSTOM — no useful structure
            if all(seg.role == SegmentRole.CUSTOM for seg in segments):
                continue

            rule = NumberingRule(
                segments=segments,
                example_value=value,
                doc_number_type=key,
            )
            pattern = rule.to_format_string()
            if not pattern:
                continue

            logger.info(
                "  [NUMBERING] Inferred from literal: field=%s, value=%r, pattern=%r",
                key, value, pattern,
            )
            return {
                "field": key,
                "pattern": pattern,
                "confidence": f"1/{template_count}",
                "consistent": False,
                "inferred_from_literal": True,
            }

    logger.debug("  [NUMBERING] No numbering pattern field found")
    return None


def _merge_item_columns(templates: Dict[str, Dict[str, Any]]) -> Dict[str, List[str]]:
    """
    Merge item array columns across templates.
    - confirmed: columns present in ALL templates
    - sometimes: columns present in some but not all
    """
    all_item_keys: Dict[str, int] = Counter()
    template_count_with_items = 0

    for tname, tdata in templates.items():
        props = tdata["schema"].get("properties", {})
        items_prop = props.get("items", {})
        if items_prop.get("type") != "array":
            continue

        item_props = items_prop.get("items", {}).get("properties", {})
        if not item_props:
            continue

        template_count_with_items += 1
        for col_key in item_props:
            all_item_keys[col_key] += 1

    if template_count_with_items == 0:
        logger.debug("  [ITEM COLUMNS] No templates have item arrays")
        return {"confirmed": [], "sometimes": []}

    confirmed = sorted(
        k for k, count in all_item_keys.items()
        if count == template_count_with_items
    )
    sometimes = sorted(
        k for k, count in all_item_keys.items()
        if count < template_count_with_items
    )

    logger.info(
        "  [ITEM COLUMNS] confirmed=%s, sometimes=%s",
        confirmed, sometimes,
    )

    return {"confirmed": confirmed, "sometimes": sometimes}


def _detect_currency(
    templates: Dict[str, Dict[str, Any]],
    storage_dir: Path,
) -> Optional[str]:
    """
    Detect currency by checking if any template's JSX uses formatCurrency.
    Returns currency code from constants, or None.
    """
    for tname, tdata in templates.items():
        jsx_path = storage_dir / tdata["jsx_file"]
        if not jsx_path.is_file():
            continue
        try:
            jsx_content = jsx_path.read_text(encoding="utf-8")
            if "formatCurrency" in jsx_content:
                from shared.constants import DEFAULT_CURRENCY_CODE
                logger.info("  [CURRENCY] Detected %s (from %s)", DEFAULT_CURRENCY_CODE, tdata["jsx_file"])
                return DEFAULT_CURRENCY_CODE
        except OSError:
            continue

    logger.debug("  [CURRENCY] No formatCurrency found in any JSX")
    return None
