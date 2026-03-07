import json
import math
from typing import Dict, Any, List

from ..DocumentState import DocumentState
from ...config.settings import settings

# Tolerance for floating-point arithmetic comparison (e.g. rounding from OCR)
ARITHMETIC_TOLERANCE = 0.02  # $0.02

MANDATORY_FIELDS = ["customer_name", "document_date", "total", "line_items"]


def _check_mandatory_fields(data: Dict[str, Any]) -> List[Dict[str, str]]:
    """Check that required fields are present and non-empty."""
    errors = []
    for field in MANDATORY_FIELDS:
        value = data.get(field)
        if value is None:
            errors.append({
                "rule": "mandatory_field",
                "field": field,
                "severity": "error",
                "message": f"Missing mandatory field: {field}",
            })
        elif field == "line_items" and (not isinstance(value, list) or len(value) == 0):
            errors.append({
                "rule": "mandatory_field",
                "field": field,
                "severity": "error",
                "message": "line_items is empty — document has no extractable items",
            })
    return errors


def _check_arithmetic(data: Dict[str, Any]) -> List[Dict[str, str]]:
    """Validate that sum(line_items.amount) ≈ total (within tolerance)."""
    issues = []
    line_items = data.get("line_items", [])
    total = data.get("total")

    if total is None or not line_items:
        return issues  # Can't verify without both sides

    computed_sum = 0.0
    for i, item in enumerate(line_items):
        amount = item.get("amount")
        if amount is not None:
            computed_sum += amount
        else:
            # Try to derive amount from qty * unit_price
            qty = item.get("quantity")
            unit_price = item.get("unit_price")
            if qty is not None and unit_price is not None:
                derived = qty * unit_price
                computed_sum += derived
                issues.append({
                    "rule": "derived_amount",
                    "field": f"line_items[{i}].amount",
                    "severity": "warning",
                    "message": f"Line item {i} missing amount — derived {derived} from qty({qty}) * unit_price({unit_price})",
                })
            else:
                issues.append({
                    "rule": "missing_amount",
                    "field": f"line_items[{i}].amount",
                    "severity": "warning",
                    "message": f"Line item {i} has no amount and cannot be derived (missing qty or unit_price)",
                })

    # Check subtotal if present
    subtotal = data.get("subtotal")
    if subtotal is not None and not math.isclose(computed_sum, subtotal, abs_tol=ARITHMETIC_TOLERANCE):
        issues.append({
            "rule": "subtotal_mismatch",
            "field": "subtotal",
            "severity": "warning",
            "message": f"sum(line_items) = {computed_sum:.2f} != subtotal = {subtotal:.2f}",
        })

    # Account for discount and tax when comparing to total
    discount = data.get("discount") or 0.0
    tax = data.get("tax") or 0.0
    expected_total = computed_sum - discount + tax

    if not math.isclose(expected_total, total, abs_tol=ARITHMETIC_TOLERANCE):
        issues.append({
            "rule": "total_mismatch",
            "field": "total",
            "severity": "error",
            "message": (
                f"Arithmetic mismatch: sum(line_items)={computed_sum:.2f} "
                f"- discount={discount:.2f} + tax={tax:.2f} "
                f"= {expected_total:.2f}, but total={total:.2f}"
            ),
        })

    return issues


def _check_line_item_consistency(data: Dict[str, Any]) -> List[Dict[str, str]]:
    """Validate individual line item math: qty * unit_price ≈ amount."""
    issues = []
    for i, item in enumerate(data.get("line_items", [])):
        qty = item.get("quantity")
        unit_price = item.get("unit_price")
        amount = item.get("amount")

        if qty is not None and unit_price is not None and amount is not None:
            expected = qty * unit_price
            if not math.isclose(expected, amount, abs_tol=ARITHMETIC_TOLERANCE):
                issues.append({
                    "rule": "line_item_math",
                    "field": f"line_items[{i}]",
                    "severity": "warning",
                    "message": (
                        f"Line {i}: qty({qty}) * unit_price({unit_price}) "
                        f"= {expected:.2f} != amount({amount:.2f})"
                    ),
                })
    return issues


def _check_date_format(data: Dict[str, Any]) -> List[Dict[str, str]]:
    """Verify dates are in YYYY-MM-DD format."""
    import re
    issues = []
    iso_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")

    for field in ("document_date", "valid_until"):
        value = data.get(field)
        if value is not None and not iso_pattern.match(value):
            issues.append({
                "rule": "date_format",
                "field": field,
                "severity": "warning",
                "message": f"{field} is not ISO 8601: '{value}' (expected YYYY-MM-DD)",
            })
    return issues


async def validate_business_logic(state: DocumentState) -> Dict[str, Any]:
    """
    Step 6: Deterministic business logic validation on normalized_data.
    Checks mandatory fields, arithmetic consistency, and data format.
    Always continues to merge — the report is informational.
    """
    normalized_data = state.get("normalized_data", {})
    job_id = state["job_id"]

    all_issues: List[Dict[str, str]] = []
    all_issues.extend(_check_mandatory_fields(normalized_data))
    all_issues.extend(_check_arithmetic(normalized_data))
    all_issues.extend(_check_line_item_consistency(normalized_data))
    all_issues.extend(_check_date_format(normalized_data))

    errors = [i for i in all_issues if i["severity"] == "error"]
    warnings = [i for i in all_issues if i["severity"] == "warning"]
    passed = len(errors) == 0

    report = {
        "passed": passed,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }

    # Persist report to disk
    job_dir = settings.STORAGE_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    status = "PASS" if passed else "FAIL"
    print(
        f"[VALIDATE_BIZ] {status} — "
        f"{len(errors)} error(s), {len(warnings)} warning(s)"
    )

    return {
        "validation_report": report,
        "metadata": {
            **state.get("metadata", {}),
            "validation_passed": passed,
        },
    }
