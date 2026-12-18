from typing import Any, Optional
import logging
from finance_agent.utils.tool_input_parser import ToolInputError
from finance_agent.utils.constants import QuotationDefaults
from storage.tinydb_quotation_store import quotation_db
from util_services.prompt_registry import quotation_numbering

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


# ============================================================================
# Rule-driven generation bridge
# ============================================================================

def _try_rule_driven_generation(
    template_id: str,
    job_no: str,
    is_revision: bool,
) -> Optional[dict[str, Any]]:
    """
    Rule-driven numbering was backed by Supabase and is not used by the agent
    flow (template_id is never supplied). Disabled after the TinyDB migration;
    the legacy sequence logic below handles all numbering. Always returns None.
    """
    return None


# ============================================================================
# Main Tool Function
# ============================================================================

def create_quotation_no_tool(tool_input: Any) -> dict[str, Any]:
    """
    Quotation number for a job: omni-staged.yaml `numbering.quotation.format`
    (default "Q-{job_no}"), so the number's last suffix is always the job's.

    Input: job_no as a plain string, JSON string or dict
        ({"job_no": "JCP-25-01-1", "is_revision": false}).

    Returns {"quotation_no", "revision_str", "job_no"}:
        create_quotation_no_tool("JCP-25-01-1")
        -> {"quotation_no": "Q-JCP-25-01-1", "revision_str": "00", "job_no": "JCP-25-01-1"}

    If the job already has a quotation and `one_per_job` is on (and this is not
    an explicit revision), returns {"error": <on_existing text>,
    "existing_quotation_no", "job_no"} so the agent offers an update instead.
    With is_revision=true: same number, next revision ("01", "02", ...).
    """
    try:
        job_no, is_revision, template_id = _parse_input(tool_input)
        job_no = job_no.strip()
        rule = quotation_numbering()

        # The number is derived from the job itself (omni-staged.yaml
        # numbering.quotation.format, default "Q-{job_no}"), so its last suffix
        # always matches the job's: JCP-26-01-1 -> Q-JCP-26-01-1. The old logic
        # took a running max over every quotation of the month, which gave the
        # second job's quotation (or a repeat) "-2".
        quotation_no = rule.format.format(job_no=job_no)

        existing_rows = quotation_db.find_items_by_quo_no(quotation_no)
        owner = next((r.get("job_no") for r in existing_rows if r.get("job_no")), job_no)
        if owner != job_no:
            # Legacy data: a month-counter number that now collides with this job's.
            return {"error": f"Quotation number {quotation_no} is already used by job {owner} "
                             f"(numbered before the Q-{{job_no}} rule). Ask the user to resolve it.",
                    "job_no": job_no}
        job_quo_nos = sorted({r.get("quo_no") for r in quotation_db.find_by_job_no(job_no) if r.get("quo_no")})
        if existing_rows or job_quo_nos:
            existing = quotation_no if existing_rows else job_quo_nos[0]
            if rule.one_per_job and not is_revision:
                return {
                    "error": rule.on_existing.format(job_no=job_no, quo_no=existing),
                    "existing_quotation_no": existing,
                    "job_no": job_no,
                }
            # Revision of the job's quotation: same number, next revision.
            revs = [int(str(r.get("revision") or 0)) for r in existing_rows if str(r.get("revision") or "0").isdigit()]
            revision_str = f"{(max(revs) if revs else 0) + 1:02d}"
        else:
            revision_str = QuotationDefaults.REVISION

        return {
            "quotation_no": quotation_no,
            "revision_str": revision_str,
            # Echoed back so step 4 (create_quotation_in_db) can store the
            # exact job_no on the quotation record instead of re-deriving it.
            "job_no": job_no,
        }

    except (ValueError, ToolInputError) as e:
        return {"error": str(e)}
    except Exception as e:
        error_msg = f"Unexpected error creating quotation number: {str(e)}"
        print(f"[ERROR][create_quotation_no_tool] {error_msg}")
        return {"error": error_msg}
