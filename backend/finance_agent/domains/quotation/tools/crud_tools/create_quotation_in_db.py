from typing import Any
from finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from finance_agent.utils.constants import QuotationDefaults, QuotationStatus
from storage.tinydb_quotation_store import quotation_db
from finance_agent.prompts.quotation_prompt_template import QuotationInfo


# ============================================================================
# Business Logic Functions
# ============================================================================

def _extract_quotation_info(
    tool_input: Any
) -> tuple[QuotationInfo, str, str, str]:
    """
    Extract quotation information from various input formats.

    Args:
        tool_input: Can be dict with 'extracted_info', or QuotationInfo object

    Returns:
        Tuple of (quotation_info, quotation_no, revision_str, job_no)

    Raises:
        ValueError: If required fields are missing or invalid
    """
    if isinstance(tool_input, QuotationInfo):
        # Direct QuotationInfo object
        return tool_input, tool_input.no or '', QuotationDefaults.REVISION, ''

    # Must be dict at this point (parse_tool_input handles str->dict conversion)
    if not isinstance(tool_input, dict):
        raise ValueError(f"Expected dict or QuotationInfo, got {type(tool_input)}")

    # Extract from dict
    if 'extracted_info' not in tool_input:
        raise ValueError("'extracted_info' is required in input")

    quotation_info_data = tool_input['extracted_info']

    # Handle QuotationInfo object
    if isinstance(quotation_info_data, QuotationInfo):
        quotation_info = quotation_info_data
    # Handle dict (agent may serialize QuotationInfo to dict)
    elif isinstance(quotation_info_data, dict):
        # Reconstruct QuotationInfo from dict
        quotation_info = QuotationInfo(**quotation_info_data)
    else:
        raise ValueError(
            f"'extracted_info' must be QuotationInfo object or dict, got {type(quotation_info_data)}"
        )

    quotation_no = tool_input.get('quotation_no', quotation_info.no or '')
    revision_str = tool_input.get('revision_str', QuotationDefaults.REVISION)
    # job_no comes from step 2's output (create_quotation_no_tool echoes it
    # back) — this is the reliable link to the job; project_name is a
    # freeform work description and must not be used for that purpose.
    job_no = tool_input.get('job_no', '')

    return quotation_info, quotation_no, revision_str, job_no


def _insert_quotation_items(
    quotation_info: QuotationInfo,
    quotation_no: str,
    revision: int,
    job_no: str
) -> list[dict[str, Any]]:
    """
    Insert quotation items into the local store (one record per item), with
    client details inlined on each record.
    """
    if not quotation_info.client_name:
        raise ValueError("client_name is required")
    if not quotation_info.project_items:
        raise ValueError("No project items to insert")

    records = [
        {
            "quo_no": quotation_no,
            "job_no": job_no or None,
            "status": QuotationStatus.CREATED.value,
            "date_issued": quotation_info.date or None,
            "client_name": quotation_info.client_name,
            "client_address": quotation_info.client_address or "",
            "client_phone": quotation_info.client_phone or "",
            "project_name": quotation_info.project_name,
            "project_item_description": item.content,
            "sub_amount": float(item.subtotal),
            "total_amount": float(quotation_info.total_amount),
            "currency": quotation_info.currency,
            "revision": str(revision),
            "quantity": float(item.quantity),
            "unit": item.unit,
        }
        for item in quotation_info.project_items
    ]

    inserted_rows = quotation_db.insert_items(records)

    if not inserted_rows:
        raise ValueError("Failed to insert quotation items: no data returned")

    return inserted_rows


def _format_creation_response(
    quotation_no: str,
    inserted_rows: list[dict[str, Any]]
) -> dict[str, Any]:
    """
    Format the response for successful quotation creation.

    Args:
        quotation_no: Created quotation number
        inserted_rows: List of inserted item records

    Returns:
        Dict with success status and item details
    """
    return {
        "success": True,
        "quotation_no": quotation_no,
        "items_inserted": len(inserted_rows),
        "items": [
            {
                "id": row["id"],
                "project_item_description": row["project_item_description"],
                "sub_amount": row["sub_amount"],
                "quantity": row["quantity"],
                "unit": row["unit"]
            }
            for row in inserted_rows
        ]
    }


# ============================================================================
# Main Tool Function
# ============================================================================

def create_quotation_in_db(tool_input: Any) -> dict[str, Any]: 
    """
    Create a new quotation in the database based on the quotation information.

    This function handles the complete quotation creation workflow:
    1. Extracts and validates quotation information
    2. Inserts quotation items (ONE ROW PER ITEM), with client details
       (name/address/phone) inlined on each row — there is no separate company record

    Important: This tool creates one database row per project item, not one row
    for the entire quotation. Each item has its own sub_amount, while all items
    share the same total_amount.

    Args:
        tool_input: Can be either:
            - Dict with keys:
                - extracted_info: QuotationInfo Pydantic object (required)
                - quotation_no: Quotation number (optional, defaults to info.no)
                - revision_str: Revision string (optional, defaults to "00")
                - job_no: Job number from step 2's output (required to link the
                  quotation to its job — project_name is a freeform description
                  and is NOT a reliable job identifier)
            - QuotationInfo Pydantic object directly

    Returns:
        dict: Success response with structure:
            {
                "success": True,
                "quotation_no": "Q-JCP-25-01-1",
                "items_inserted": 2,
                "items": [
                    {
                        "id": 1,
                        "project_item_description": "支撐架計算",
                        "sub_amount": 7000.0,
                        "quantity": 1.0,
                        "unit": "Lot"
                    },
                    ...
                ]
            }

        On error: {"error": "error message"}

    Examples:
        >>> # With dict input
        >>> result = create_quotation_in_db({
        ...     "extracted_info": quotation_info_obj,
        ...     "quotation_no": "Q-JCP-25-01-1",
        ...     "revision_str": "00"
        ... })

        >>> # With QuotationInfo object
        >>> result = create_quotation_in_db(quotation_info_obj)

    Workflow:
        1. Parse input and extract quotation info
        2. Validate client_name exists
        3. Insert one row per project item with:
           - Individual sub_amount per item
           - Shared total_amount across all items
           - quantity = item.quantity (e.g., 1)
           - unit = item.unit (e.g., "Lot")
        4. Return success response with created items

    Field Mapping:
        - quantity ← item.quantity (numeric, e.g., 1)
        - unit ← item.unit (string, e.g., "Lot")
        - sub_amount ← item.subtotal (per item)
        - total_amount ← quotation_info.total_amount (same for all)
    """
    try:
        # Parse tool input first (handles JSON string -> dict conversion)
        if isinstance(tool_input, str):
            tool_input = parse_tool_input(
                tool_input,
                required_keys=['extracted_info'],
                tool_name="create_quotation_in_db"
            )

        # Extract and validate quotation information
        quotation_info, quotation_no, revision_str, job_no = _extract_quotation_info(tool_input)

        # Parse revision
        revision = int(revision_str) if revision_str else 0

        # Insert quotation items (one record per item)
        inserted_rows = _insert_quotation_items(
            quotation_info=quotation_info,
            quotation_no=quotation_no,
            revision=revision,
            job_no=job_no
        )

        # Format and return success response
        return _format_creation_response(quotation_no, inserted_rows)

    except (ValueError, ToolInputError) as e:
        return {"error": str(e)}
    except Exception as e:
        error_msg = f"Unexpected error creating quotation: {str(e)}"
        print(f"[ERROR][create_quotation_in_db] {error_msg}")
        return {"error": error_msg}
