from __future__ import annotations

from typing import Any, Optional
from .agent_response import AgentResponse, ResponseStatus


def normalize_response(agent_name: str, response: Any) -> AgentResponse:
    """
    Normalize any agent response format to standardized AgentResponse.

    Supported inputs:
    - None
    - str
    - dict (flat or nested, e.g. {"status": "...", "result": {...}})
    - any other object (fallback to str)
    """
    # None -> EMPTY
    if response is None:
        return AgentResponse(
            agent_name=agent_name,
            status=ResponseStatus.EMPTY,
            message="No response."
        )

    # string -> PARTIAL
    if isinstance(response, str):
        return AgentResponse(
            agent_name=agent_name,
            status=ResponseStatus.PARTIAL,
            message=response
        )

    # dict -> parse
    if isinstance(response, dict):
        status = _extract_status(response)
        message = _extract_message(response)

        warnings = _normalize_warnings(response.get("warnings"))
        error_details = _extract_error_details(response, status)

        return AgentResponse(
            agent_name=agent_name,
            status=status,
            message=message,
            data=response,  # Preserve original for debugging
            warnings=warnings,
            error_details=error_details
        )

    # fallback
    return AgentResponse(
        agent_name=agent_name,
        status=ResponseStatus.PARTIAL,
        message=str(response)
    )


# ------------------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------------------

def _extract_message(data: dict) -> str:
    """
    Extract a human-readable message from common fields.

    Handles:
    - New worker format: {"final_response": "...", "needs_clarification": bool, ...}
    - Nested wrapper: {"status": "...", "result": {...}}
    - Legacy fields: "agent_output", "message", "synthesized_message"
    - Finance legacy: "quotation_response": {"agent_output": "..."}
    """
    # 1) New / preferred top-level fields
    msg = (
        data.get("finance_flow_output") or
        data.get("final_response") or
        data.get("agent_output") or
        data.get("message") or
        data.get("synthesized_message")
    )
    if msg:
        return str(msg)

    # 2) Nested "result" envelope
    result = data.get("result")
    if result:
        # If result is a string, use it directly
        if isinstance(result, str):
            return result
        # If result is a dict, extract message from it
        if isinstance(result, dict):
            msg = (
                result.get("finance_flow_output") or
                result.get("final_response") or
                result.get("agent_output") or
                result.get("message") or
                result.get("synthesized_message")
            )
            if msg:
                return str(msg)

    # 3) Finance legacy: quotation_response
    quotation = data.get("quotation_response")
    if isinstance(quotation, dict):
        msg = quotation.get("agent_output") or quotation.get("message")
        if msg:
            return str(msg)

    # 4) If still empty but we have "needs_clarification"
    if data.get("needs_clarification") is True:
        missing = data.get("missing_fields") or []
        if isinstance(missing, list) and missing:
            return "I need a bit more info: " + ", ".join([str(x) for x in missing])
        return "I need a bit more info to continue."

    return "Operation completed"


def _extract_status(data: dict) -> ResponseStatus:
    """
    Extract a ResponseStatus from common patterns.

    Rules:
    - status == "interrupt" -> INTERRUPT
    - needs_clarification -> PARTIAL
    - explicit error indicators -> ERROR
    - otherwise map "status" string to enum; unknown -> PARTIAL
    """
    # 1) check for interrupt first
    if data.get("status") == "interrupt":
        return ResponseStatus.INTERRUPT

    # 2) needs clarification is not "error" but not complete
    if data.get("needs_clarification") is True:
        return ResponseStatus.PARTIAL

    # 3) explicit errors
    if data.get("status") == "error" or data.get("error") or data.get("error_message") or data.get("message") == "error":
        return ResponseStatus.ERROR

    # 3) nested "quotation_response" status (legacy)
    status_str = data.get("status", "success")
    quotation = data.get("quotation_response")
    if isinstance(quotation, dict):
        status_str = quotation.get("status", status_str)

    # 4) nested wrapper: {"status": "...", "result": {...}}
    # If outer status missing, try inner status
    if status_str in (None, "", "success") and isinstance(data.get("result"), dict):
        inner = data["result"]
        inner_status = inner.get("status")
        if inner_status:
            status_str = inner_status

    try:
        return ResponseStatus(status_str)
    except Exception:
        return ResponseStatus.PARTIAL


def _normalize_warnings(warnings: Any) -> list[str]:
    if warnings is None:
        return []
    if isinstance(warnings, str):
        return [warnings]
    if isinstance(warnings, list):
        return [str(w) for w in warnings]
    return []


def _extract_error_details(data: dict, status: ResponseStatus) -> Optional[str]:
    if status != ResponseStatus.ERROR:
        return None

    # prefer explicit error fields
    err = data.get("error") or data.get("error_message") or data.get("error_details")
    if err:
        return str(err)

    # sometimes error is nested under result
    result = data.get("result")
    if isinstance(result, dict):
        err = result.get("error") or result.get("error_message") or result.get("error_details")
        if err:
            return str(err)

    # fallback to message
    msg = data.get("message")
    return str(msg) if msg else "Unknown error"
