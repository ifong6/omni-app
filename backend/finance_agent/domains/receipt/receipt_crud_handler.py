import json

from langchain_core.agents import AgentAction

from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.domains.receipt.receipt_crud_tools import receipt_crud_tools
from finance_agent.services.invoke_react_agent import invoke_react_agent
from util_services import progress, language, entity_memory


def _find_render_result(intermediate_steps) -> dict | None:
    for step in intermediate_steps or []:
        if isinstance(step, tuple) and len(step) == 2:
            action, result = step
            tool_name = action.tool if hasattr(action, "tool") else str(action)
            if "fill_and_render_receipt_tool" in str(tool_name) and isinstance(result, dict):
                if result.get("success") and result.get("jsx_code"):
                    return result
    return None


def _build_attached_document(render_result: dict | None) -> dict | None:
    if not render_result:
        return None
    receipt_no = render_result.get("receipt_no") or "receipt"
    return {
        "id": receipt_no,
        "name": f"{receipt_no} Receipt",
        "doc_type": render_result.get("doc_type", "receipt"),
        "jsx_code": render_result["jsx_code"],
        "data": render_result.get("data") or {},
    }


def _create_receipt_fixed(user_input: str, info: dict, session_id: str | None) -> dict | None:
    """Number → save → render in code, with the details the user confirmed
    (info_extractor fills them). A model choosing these fixed steps dropped the
    cheque details. None (→ the agent) when the receipt details aren't ready."""
    if not (info.get("amount_mop") and info.get("received_from") and info.get("invoice_number")):
        return None
    tools = {t.name: t for t in receipt_crud_tools}
    steps: list = []

    def call(name: str, tool_input):
        progress.step(session_id, f"tool:{name}")
        token = language.set_active_session(session_id)
        try:
            raw = tools[name].invoke(tool_input)
            entity_memory.capture(session_id, raw)
        except Exception as exc:
            raw = {"error": str(exc)}
        finally:
            language.reset_active_session(token)
        print(f"  [FIXED] {name}({str(tool_input)[:120]}) -> {str(raw)[:160]}")
        steps.append((AgentAction(tool=name, tool_input=tool_input, log="fixed receipt sequence"), raw))
        return raw

    numbered = call("create_receipt_no_tool", info["invoice_number"])
    if not isinstance(numbered, dict) or not numbered.get("receipt_no"):
        return None
    rec_no = numbered["receipt_no"]
    saved = call("create_receipt_in_db", json.dumps({
        "receipt_no": rec_no,
        "received_from": info.get("received_from"),
        "amount_mop": info.get("amount_mop"),
        "amount_chinese": info.get("amount_chinese"),
        "invoice_number": info.get("invoice_number"),
        "payment_for": info.get("payment_for"),
        "project_name": info.get("project_name"),
        "bank_name": info.get("bank_name") or "",
        "check_number": info.get("check_number") or "",
        "date": info.get("date"),
        "currency": info.get("currency") or "MOP",
    }, ensure_ascii=False))
    if not (isinstance(saved, dict) and saved.get("success")):
        return {"input": user_input, "intermediate_steps": steps,
                "output": f"I couldn't save receipt {rec_no}: {saved}"}
    call("fill_and_render_receipt_tool", rec_no)
    method = {"cash": "cash", "cheque": "cheque", "transfer": "bank transfer"}.get(info.get("payment_method") or "")
    details = ", ".join(x for x in (
        method,
        f"cheque no. {info['check_number']}" if info.get("check_number") else "",
        info.get("bank_name") or "") if x)
    return {"input": user_input, "intermediate_steps": steps, "output": (
        f"Receipt {rec_no} is ready: received {info.get('currency') or 'MOP'} {float(info['amount_mop']):,.2f} "
        f"from {info.get('received_from')} for invoice {info.get('invoice_number')}, dated {info.get('date')}"
        + (f" ({details})." if details else "."))}


def receipt_crud_handler_node(state: FinanceAgentState):
    progress.step(state.get("session_id"), "node:receipt_crud_handler")
    print("[FINANCE FLOW_INVOKE][receipt_crud_handler_node]")

    user_input = state.get("user_input", "")
    extracted_info = state.get("extracted_info") or {}
    active_context = state.get("active_context") or {}

    # The receipt fields (received_from, invoice_number, amount, etc.) are already
    # resolved from the client's latest invoice and live in extracted_info.
    rich_input = user_input
    if extracted_info:
        context_str = json.dumps(extracted_info, ensure_ascii=False, default=str)
        rich_input = (
            f"{user_input}\n\n"
            f"[PRE-EXTRACTED CONTEXT]:\n{context_str}\n"
            f"(Use invoice_number above as the reference for create_receipt_no_tool; "
            f"use received_from/amount_mop/invoice_number/payment_for/project_name/date "
            f"EXACTLY as given for create_receipt_in_db, and bank_name/check_number exactly as given "
            f"(blank when blank) — the amount and payment details were confirmed with the user.)"
        )

    active_quo_no = active_context.get("active_quo_no")
    active_job_no = active_context.get("active_job_no")
    if active_quo_no or active_job_no:
        rich_input += (
            f"\n\n[ACTIVE PAGE] quotation_no={active_quo_no or 'unknown'}, "
            f"job_no={active_job_no or 'unknown'}"
        )

    try:
        response = (_create_receipt_fixed(user_input, extracted_info, state.get("session_id"))
                    or invoke_react_agent(tools=receipt_crud_tools, user_input=rich_input,
                                          session_id=state.get("session_id")))
        render_result = _find_render_result(response.get("intermediate_steps"))
        return {
            "index": state.get("index", 0) + 1,
            "handler_result": response,
            "attached_document": _build_attached_document(render_result),
        }
    except Exception as e:
        print(f"❌ ERROR in receipt_crud_handler_node: {e}")
        import traceback
        traceback.print_exc()
        return {
            "index": state.get("index", 0) + 1,
            "handler_result": {
                "output": f"Error processing receipt request: {e}",
                "intermediate_steps": [],
            },
        }
