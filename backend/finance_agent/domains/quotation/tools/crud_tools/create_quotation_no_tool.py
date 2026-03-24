from typing import Any, Optional
import logging
import re
from finance_agent.utils.tool_input_parser import parse_tool_input_as_string, ToolInputError
from finance_agent.utils.constants import (
    DatabaseSchema,
    QuotationFields,
    QuotationPrefixes,
    QuotationDefaults
)
from database.db_helper import DatabaseError
from database.supabase.db_connection import execute_query

logger = logging.getLogger(__name__)


# ============================================================================
# Business Logic Functions
# ============================================================================

def _parse_input(tool_input: Any) -> tuple[str, bool, Optional[str]]:
    """
    Parse and validate tool input.

    Args:
        tool_input: Can be JSON string, dict, or plain string

    Returns:
        Tuple of (job_no, is_revision, template_id)

    Raises:
        ValueError: If job_no is missing
    """
    template_id = None

    # Handle dict input
    if isinstance(tool_input, dict):
        job_no = tool_input.get('job_no')
        is_revision = tool_input.get('is_revision', False)
        template_id = tool_input.get('template_id')
    # Handle string input (try JSON first, then plain string)
    elif isinstance(tool_input, str):
        import json
        try:
            params = json.loads(tool_input)
            job_no = params.get('job_no')
            is_revision = params.get('is_revision', False)
            template_id = params.get('template_id')
        except json.JSONDecodeError:
            # Plain string - treat as job_no
            job_no = tool_input
            is_revision = False
    else:
        raise ValueError(f"Unexpected input type: {type(tool_input)}")

    if not job_no:
        raise ValueError("job_no is required")

    return job_no, is_revision, template_id


def _generate_quotation_prefix(job_no: str) -> str:
    """
    Generate quotation prefix from job number.

    Removes the last part after the final dash and adds "Q-" prefix.

    Args:
        job_no: Job number (e.g., "JCP-25-01-1")

    Returns:
        Quotation prefix (e.g., "Q-JCP-25-01")

    Examples:
        >>> _generate_quotation_prefix("JCP-25-01-1")
        "Q-JCP-25-01"
        >>> _generate_quotation_prefix("ABC-2024-05-2")
        "Q-ABC-2024-05"
    """
    parts = job_no.rsplit("-", 1)  # Split from right, only once
    job_no_base = parts[0]
    return f"{QuotationPrefixes.QUOTATION}{job_no_base}"


def _fetch_existing_quotations(quotation_prefix: str) -> list[dict[str, Any]]:
    """
    Fetch existing quotations with the given prefix.

    Args:
        quotation_prefix: Quotation prefix to search for

    Returns:
        List of existing quotation records
    """
    quotations = execute_query(
        f"""
        SELECT {QuotationFields.QUO_NO}
        FROM {DatabaseSchema.QUOTATION_TABLE}
        WHERE {QuotationFields.QUO_NO} LIKE %s
        ORDER BY {QuotationFields.QUO_NO} DESC
        """,
        params=(f"{quotation_prefix}-%",),
        fetch_results=True
    )

    # Convert RealDictRow to regular dict for type safety
    if not quotations:
        return []

    return [dict(row) for row in quotations]


def _parse_sequence_and_revision(
    existing_quotations: list[dict[str, Any]]
) -> tuple[int, dict[int, int]]:
    """
    Parse existing quotation numbers to extract max sequence and revisions.

    Args:
        existing_quotations: List of quotation records

    Returns:
        Tuple of (max_sequence_number, sequence_revisions_dict)
        where sequence_revisions_dict is {seq_num: max_revision}

    Examples:
        Input: ["Q-JCP-25-01-q1-R00", "Q-JCP-25-01-q1-R01", "Q-JCP-25-01-q2-R00"]
        Output: (2, {1: 1, 2: 0})
    """
    max_seq = 0
    seq_revisions = {}  # {seq_num: max_revision}

    for row in existing_quotations:
        quo_no = row[QuotationFields.QUO_NO]

        # Extract sequence and revision from pattern like "Q-JCP-25-01-q2-R01"
        # Support both old format (r0) and new format (R00)
        match = re.search(r'-q(\d+)-[rR](\d+)$', quo_no)
        if match:
            seq_num = int(match.group(1))
            rev_num = int(match.group(2))
            max_seq = max(max_seq, seq_num)

            # Track max revision for each sequence
            if seq_num not in seq_revisions:
                seq_revisions[seq_num] = rev_num
            else:
                seq_revisions[seq_num] = max(seq_revisions[seq_num], rev_num)

    return max_seq, seq_revisions


def _calculate_next_sequence_and_revision(
    is_revision: bool,
    max_seq: int,
    seq_revisions: dict[int, int]
) -> tuple[str, str]:
    """
    Calculate the next sequence number and revision.

    Args:
        is_revision: True if creating revision, False if new sequence
        max_seq: Maximum sequence number found
        seq_revisions: Dict mapping sequence numbers to their max revisions

    Returns:
        Tuple of (sequence_string, revision_string)

    Examples:
        >>> # New sequence
        >>> _calculate_next_sequence_and_revision(False, 2, {1: 1, 2: 0})
        ("q3", "00")

        >>> # New revision of existing sequence
        >>> _calculate_next_sequence_and_revision(True, 2, {1: 1, 2: 0})
        ("q2", "01")
    """
    if is_revision:
        # Create a new revision of the latest sequence
        seq_no = f"{QuotationPrefixes.SEQUENCE}{max_seq}"
        latest_revision = seq_revisions.get(max_seq, 0)
        revision_str = f"{latest_revision + 1:02d}"
    else:
        # Create a new sequence with revision "00"
        seq_no = f"{QuotationPrefixes.SEQUENCE}{max_seq + 1}"
        revision_str = QuotationDefaults.REVISION

    return seq_no, revision_str


# ============================================================================
# Rule-driven generation bridge
# ============================================================================

def _try_rule_driven_generation(
    template_id: str,
    job_no: str,
    is_revision: bool,
) -> Optional[dict[str, Any]]:
    """
    Attempt to generate a quotation number using the confirmed NumberingRule
    for *template_id*. Returns the result dict or None if no confirmed rule.
    """
    try:
        from feature.numbering.repository import SupabaseNumberingRuleRepository
        from feature.numbering.models import NumberingRule, NumberSegment
        from feature.numbering.generator import DocNumberGenerator
        from feature.numbering.supabase_sequence_store import SupabaseSequenceStore

        repo = SupabaseNumberingRuleRepository()
        row = repo.get_confirmed_rule(template_id, "quotation_number")
        if row is None:
            return None

        segments = [NumberSegment.model_validate(s) for s in row["segments"]]
        rule = NumberingRule(
            segments=segments,
            example_value=row["example_value"],
            format_pattern=row.get("format_pattern"),
            doc_number_type=row["doc_number_type"],
            status=row["status"],
            enable_revision=row["enable_revision"],
        )

        job_no_base = job_no.rsplit("-", 1)[0]
        gen = DocNumberGenerator(SupabaseSequenceStore())
        number = gen.generate(
            rule=rule,
            context={"job_ref": job_no_base, "template_id": template_id},
            is_revision=is_revision,
        )

        # Parse revision from generated number for backward-compatible return
        rev_match = re.search(r'[rR](\d+)$', number)
        if rev_match:
            revision_str = rev_match.group(1)
            quotation_no = number[:rev_match.start()].rstrip("-/.")
        else:
            revision_str = "00"
            quotation_no = number

        return {"quotation_no": quotation_no, "revision_str": revision_str}

    except Exception as e:
        logger.error("Rule-driven generation failed, falling back to legacy", exc_info=True)
        return None


# ============================================================================
# Main Tool Function
# ============================================================================

def create_quotation_no_tool(tool_input: Any) -> dict[str, Any]:
    """
    Generate a new quotation number based on the given job number with sequence
    and revision tracking.

    This tool creates unique quotation numbers following the pattern:
    Q-{job_no_base}-q{sequence}-R{revision}

    The tool maintains two counters:
    - Sequence number (q1, q2, q3, ...): Increments for new quotations
    - Revision number (R00, R01, R02, ...): Increments for revisions of same quotation

    Args:
        tool_input: Can be either:
            - JSON string: '{"job_no": "JCP-25-01-1", "is_revision": false, "template_id": "..."}'
            - Dictionary: {"job_no": "JCP-25-01-1", "is_revision": true, "template_id": "..."}
            - Plain string: "JCP-25-01-1" (is_revision defaults to False)

    Required Parameter:
        - job_no: Job number (e.g., "JCP-25-01-1")

    Optional Parameters:
        - is_revision: Boolean (default False)
            - False: Create new sequence (increment q), reset revision to R00
            - True: Keep same sequence (same q), increment revision (R01, R02, ...)
        - template_id: UUID of the template (if provided, uses rule-driven generation)

    Returns:
        dict: {
            "quotation_no": str (e.g., "Q-JCP-25-01-q1"),
            "revision_str": str (e.g., "00", "01", "02")
        }

        On error: {"error": "error message"}

    Examples:
        >>> # First quotation for a job
        >>> create_quotation_no_tool("JCP-25-01-1")
        {"quotation_no": "Q-JCP-25-01-q1", "revision_str": "00"}

        >>> # Second quotation (new sequence)
        >>> create_quotation_no_tool({"job_no": "JCP-25-01-1", "is_revision": False})
        {"quotation_no": "Q-JCP-25-01-q2", "revision_str": "00"}

        >>> # Revision of first quotation
        >>> create_quotation_no_tool({"job_no": "JCP-25-01-1", "is_revision": True})
        {"quotation_no": "Q-JCP-25-01-q1", "revision_str": "01"}

        >>> # Rule-driven: uses confirmed numbering rule from template
        >>> create_quotation_no_tool({"job_no": "JCP-25-01-1", "template_id": "abc-123"})
        {"quotation_no": "QT-JCP-25-01-001", "revision_str": "00"}

    Workflow:
        1. Parse input to get job_no, is_revision, and optional template_id
        2. If template_id provided: try rule-driven generation via DocNumberGenerator
        3. Fallback: legacy hardcoded Q- prefix logic
        4. Return quotation number and revision string

    Full Quotation Number Format:
        The complete quotation number stored in the database combines:
        - quotation_no: "Q-JCP-25-01-q1"
        - revision: "R01"
        - Full: "Q-JCP-25-01-q1-R01"
    """
    try:
        # Parse and validate input
        job_no, is_revision, template_id = _parse_input(tool_input)

        # Try rule-driven generation if template_id is provided
        if template_id:
            result = _try_rule_driven_generation(template_id, job_no, is_revision)
            if result is not None:
                return result

            # Block if rules exist but are still pending review
            try:
                from feature.numbering.repository import SupabaseNumberingRuleRepository
                repo = SupabaseNumberingRuleRepository()
                all_rules = repo.get_rules_by_template(template_id)
                has_pending = any(
                    r.get("field_key") == "quotation_number"
                    and r.get("status") == "pending_review"
                    for r in all_rules
                )
                if has_pending:
                    return {
                        "error": (
                            "Numbering rule for this template is pending review. "
                            "Please confirm the numbering format in template settings "
                            "before generating document numbers."
                        )
                    }
            except Exception:
                logger.error(
                    "Failed to check pending_review rules for template=%s",
                    template_id,
                    exc_info=True,
                )

            logger.info("No confirmed rule for template=%s, using legacy logic", template_id)

        # Generate quotation prefix from job number
        quotation_prefix = _generate_quotation_prefix(job_no)

        # Fetch existing quotations with this prefix
        existing_quotations = _fetch_existing_quotations(quotation_prefix)

        # Determine sequence and revision numbers
        if not existing_quotations:
            # First quotation for this project
            seq_no = f"{QuotationPrefixes.SEQUENCE}1"
            revision_str = QuotationDefaults.REVISION
        else:
            # Parse existing quotations
            max_seq, seq_revisions = _parse_sequence_and_revision(existing_quotations)

            # Calculate next sequence and revision
            seq_no, revision_str = _calculate_next_sequence_and_revision(
                is_revision, max_seq, seq_revisions
            )

        # Build final quotation number (without revision suffix)
        quotation_no = f"{quotation_prefix}-{seq_no}"

        return {
            "quotation_no": quotation_no,
            "revision_str": revision_str
        }

    except (ValueError, ToolInputError) as e:
        return {"error": str(e)}
    except DatabaseError as e:
        return {"error": f"Database error: {str(e)}"}
    except Exception as e:
        error_msg = f"Unexpected error creating quotation number: {str(e)}"
        print(f"[ERROR][create_quotation_no_tool] {error_msg}")
        return {"error": error_msg}
