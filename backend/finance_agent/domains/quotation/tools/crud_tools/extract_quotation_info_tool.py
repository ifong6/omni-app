from typing import Any, Dict
import datetime
import re
from finance_agent.utils.tool_input_parser import parse_tool_input, ToolInputError
from util_services.llm_wrapper import invoke_llm, workflow_model
from util_services.prompt_registry import get_prompt
from finance_agent.prompts.quotation_prompt_template import (
    QuotationInfoExtractOutput,
    QuotationInfo,
    ProjectItem,
)


# ============================================================================
# Business Logic Functions
# ============================================================================

def _validate_extraction_params(params: Dict[str, Any]) -> None:
    """
    Validate that all required parameters for extraction are present.

    Args:
        params: Parsed parameters

    Raises:
        ValueError: If any required parameter is missing
    """
    required = ['user_input', 'client_info', 'quotation_no']
    missing = [key for key in required if not params.get(key)]

    if missing:
        raise ValueError(
            f"Missing required parameters: {', '.join(missing)}. "
            "Make sure to fetch job_no, client_info, and create quotation_no first."
        )


def _build_extraction_prompt(
    user_input: str,
    client_info: Dict[str, Any],
    quotation_no: str
) -> str:
    """
    Build the prompt for LLM extraction.

    Args:
        user_input: User's quotation request
        client_info: Client company information
        quotation_no: Generated quotation number

    Returns:
        Formatted system prompt for extraction
    """
    current_date = datetime.datetime.now().strftime("%Y-%m-%d")

    return get_prompt(
        "finance.extract_quotation",
        user_input=user_input,
        client_info=client_info,
        quotation_no=quotation_no,
        date=current_date
    )


def _invoke_llm_extraction(prompt: str) -> QuotationInfo:
    """
    Invoke LLM to extract structured quotation information.

    Args:
        prompt: Formatted extraction prompt

    Returns:
        QuotationInfo: Extracted quotation information

    Raises:
        Exception: If LLM invocation fails
    """
    parsed_response = invoke_llm(prompt, QuotationInfoExtractOutput, llm_model=workflow_model())

    # parsed_response is a Pydantic QuotationInfoExtractOutput object
    # Access quotation_info via attribute
    return parsed_response.quotation_info


def _number(value: Any) -> float:
    try:
        return float(str(value).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


_LINE_END = "。．.；;，,、 \t"
_MARKER = re.compile(r"^\s*第[一二三四五六七八九十\d]+點[，,：:、\s]*")   # spoken "第一點" — the app numbers points


def _item_text(no: int, heading: str, sub_points: Any, numbered: Any = None) -> str:
    """Item description from the extractor's structure, laid out like a
    hand-made quotation: the heading plus one "<no>.k …" line per sub-point.
    A single detail the user didn't number goes on the heading line
    ("電力設施：…"). Lines carry no closing 。/；."""
    heading = str(heading or "").strip().rstrip(_LINE_END + "：:")
    points = [_MARKER.sub("", str(p)).strip().rstrip(_LINE_END) for p in (sub_points or [])]
    points = [p for p in points if p and p not in heading]
    if len(points) == 1 and not numbered:
        return f"{heading}：{points[0]}"
    return "\n".join([heading] + [f"{no}.{k} {p}" for k, p in enumerate(points, start=1)])


def _from_structured_items(params: Dict[str, Any]) -> QuotationInfo | None:
    """Build QuotationInfo from items the info extractor already structured
    (description / quantity / unit / unit_price / discount, numbers typed by the
    template schema) — no second LLM pass over the text. None when there are none."""
    items = [i for i in (params.get("items") or []) if isinstance(i, dict) and (i.get("description") or "").strip()]
    if not items:
        return None
    project_items = []
    total = 0.0
    for no, item in enumerate(items, start=1):
        content = _item_text(no, str(item["description"]).strip(), item.get("sub_points"), item.get("numbered_points"))
        quantity = _number(item.get("quantity")) or 1.0
        unit_price = _number(item.get("unit_price"))
        subtotal = quantity * unit_price - _number(item.get("discount"))
        total += subtotal
        project_items.append(ProjectItem(
            no=no,
            content=content,
            quantity=f"{quantity:g}",
            unit=str(item.get("unit") or "").strip(),
            unit_price=f"{unit_price:.2f}",
            subtotal=f"{subtotal:.2f}",
        ))
    client = params.get("client_info") or {}
    return QuotationInfo(
        client_name=str(client.get("name") or params.get("customer_name") or ""),
        client_address=str(client.get("address") or ""),
        client_phone=str(client.get("phone") or ""),
        project_name=str(params.get("project_name") or ""),
        no=params.get("quotation_no"),
        date=datetime.datetime.now().strftime("%Y-%m-%d"),
        project_items=project_items,
        total_amount=f"{total:.2f}",
        currency=str(params.get("currency") or "MOP"),
    )


# ============================================================================
# Main Tool Function
# ============================================================================

def extract_quotation_info_tool(tool_input: Any) -> QuotationInfo | Dict[str, str]:
    """
    Extract structured quotation data from user input using LLM.

    Args:
        tool_input: {"user_input": str, "client_info": dict, "quotation_no": str}

    Returns:
        QuotationInfo object with client, project items, totals, etc. or {"error": "..."}
    """
    try:
        # Parse and validate input
        params = parse_tool_input(
            tool_input,
            required_keys=['user_input', 'client_info', 'quotation_no'],
            tool_name="extract_quotation_info_tool"
        )

        # Items already structured by the info extractor (the quotation handler
        # supplies them) are used as-is — re-reading free text loses them.
        structured = _from_structured_items(params)
        if structured is not None:
            return structured

        # Validate all required fields are non-empty
        _validate_extraction_params(params)

        # Build extraction prompt
        prompt = _build_extraction_prompt(
            user_input=params['user_input'],
            client_info=params['client_info'],
            quotation_no=params['quotation_no']
        )

        # Invoke LLM to extract quotation info
        quotation_info = _invoke_llm_extraction(prompt)

        return quotation_info

    except (ValueError, ToolInputError) as e:
        return {"error": str(e)}
    except Exception as e:
        error_msg = f"Unexpected error extracting quotation info: {str(e)}"
        print(f"[ERROR][extract_quotation_info_tool] {error_msg}")
        return {"error": error_msg}
