import json
import re

from langchain_core.agents import AgentAction

from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.domains.invoice.invoice_crud_tools import invoice_crud_tools
from finance_agent.services.invoke_react_agent import invoke_react_agent
from util_services import progress, language, entity_memory


def _find_render_result(intermediate_steps) -> dict | None:
    """Pull the fill_and_render_invoice_tool result (rendered template) from
    the agent's intermediate steps."""
    for step in intermediate_steps or []:
        if isinstance(step, tuple) and len(step) == 2:
            action, result = step
            tool_name = action.tool if hasattr(action, "tool") else str(action)
            if "fill_and_render_invoice_tool" in str(tool_name) and isinstance(result, dict):
                if result.get("success") and result.get("jsx_code"):
                    return result
    return None


def _build_attached_document(render_result: dict | None) -> dict | None:
    """Shape the rendered invoice into the attached_document contract the
    frontend chat expects ({id, name, doc_type, jsx_code, data})."""
    if not render_result:
        return None
    invoice_no = render_result.get("invoice_no") or "invoice"
    return {
        "id": invoice_no,
        "name": f"{invoice_no} Invoice",
        "doc_type": render_result.get("doc_type", "invoice"),
        "jsx_code": render_result["jsx_code"],
        "data": render_result.get("data") or {},
    }


def _render(invoice_no: str, steps: list, session_id: str | None, why: str) -> None:
    """Run fill_and_render_invoice_tool in code, recorded like an agent step."""
    render = next(t for t in invoice_crud_tools if t.name == "fill_and_render_invoice_tool")
    progress.step(session_id, "tool:fill_and_render_invoice_tool")
    token = language.set_active_session(session_id)
    try:
        raw = render.invoke(invoice_no)
        entity_memory.capture(session_id, raw)
    except Exception as exc:
        raw = {"error": str(exc)}
    finally:
        language.reset_active_session(token)
    print(f"  [FIXED] fill_and_render_invoice_tool({invoice_no}) — {why}")
    steps.append((AgentAction(tool="fill_and_render_invoice_tool", tool_input=invoice_no, log=why), raw))


def _render_if_skipped(response: dict, session_id: str | None) -> dict:
    """The agent saved the invoice but didn't render it (STEP 3): render it here, so
    the chat shows the document the reply asks the user to review."""
    steps = list(response.get("intermediate_steps") or [])
    if _find_render_result(steps):
        return response
    invoice_no = next((result.get("invoice_no") for action, result in reversed(steps)
                       if getattr(action, "tool", "") == "create_invoice_in_db"
                       and isinstance(result, dict) and result.get("success")), None)
    if not invoice_no:
        return response
    _render(invoice_no, steps, session_id, "the agent skipped the render step")
    return {**response, "intermediate_steps": steps}


_INV_NO_RE = re.compile(r"INV-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+", re.I)


def _invoice_to_show(text: str, active_context: dict, session_id: str | None) -> str | None:
    """Which invoice "show me the invoice" means: a number in the text → the newest
    invoice of the quotation the text / page points to (number, job, client, project)
    → the invoice this conversation last worked on."""
    from storage.tinydb_invoice_store import invoice_db
    from finance_agent.services.history_lookup import history_look_up
    m = _INV_NO_RE.search(text or "")
    if m and invoice_db.find_items_by_inv_no(m.group(0).upper()):
        return m.group(0).upper()
    found = history_look_up(text, active_context, None)
    if found:
        newest = next((r["inv_no"] for r in invoice_db.list_all()
                       if r.get("quo_ref") == found["quo_no"] and r.get("inv_no")), None)
        if newest:
            return newest
    recent = next((e.get("invoice_no") for e in entity_memory.get(session_id).get("invoices") or []
                   if e.get("invoice_no")), None)
    return recent if recent and invoice_db.find_items_by_inv_no(recent) else None


def _show_invoice(state: FinanceAgentState) -> dict:
    """invoice:view — render the invoice so the chat attaches it. Read-only."""
    from storage.tinydb_invoice_store import invoice_db
    user_input = state.get("user_input", "")
    session_id = state.get("session_id")
    inv_no = _invoice_to_show(user_input, state.get("active_context") or {}, session_id)
    rows = invoice_db.find_items_by_inv_no(inv_no) if inv_no else []
    if not rows:
        output = ("I couldn't find an invoice to show. Which client, project, quotation or invoice number is it? "
                  "(No invoice has been issued for it yet, if it is new.)")
        return {"index": state.get("index", 0) + 1,
                "handler_result": {"input": user_input, "output": output, "intermediate_steps": []}}
    steps: list = []
    _render(inv_no, steps, session_id, "show the invoice")
    first = rows[0]
    total = first.get("total_amount")
    money = f"{first.get('currency') or ''} {float(total):,.2f}".strip() if total is not None else ""
    output = (f"Shown below (the user asked to see it; nothing was changed): invoice {inv_no} for "
              f"{first.get('client_name') or ''} — {first.get('project_name') or ''}, {len(rows)} item(s)"
              + (f", total {money}." if money else "."))
    return {"index": state.get("index", 0) + 1,
            "handler_result": {"input": user_input, "output": output, "intermediate_steps": steps},
            "attached_document": _build_attached_document(_find_render_result(steps))}


def _create_invoice_fixed(user_input: str, extracted_info: dict, session_id: str | None) -> dict | None:
    """Issuing an invoice for a known quotation with the items already confirmed is a fixed
    sequence (number -> save -> render): run it in code. The agent took ~4 LLM rounds for it
    and once copied the job number wrong (INV-JCP-… for job JICP-…). None = let the agent
    handle it (no source quotation, or no confirmed items)."""
    from storage.tinydb_quotation_store import quotation_db
    quo_no = extracted_info.get("quotation_no")
    items = extracted_info.get("items")
    if not quo_no or not isinstance(items, list) or not items or not quotation_db.find_items_by_quo_no(quo_no):
        return None
    tools = {t.name: t for t in invoice_crud_tools}
    steps: list = []

    def call(name: str, tool_input: str):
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
        steps.append((AgentAction(tool=name, tool_input=tool_input, log="fixed invoice sequence"), raw))
        return raw

    def done(output: str) -> dict:
        return {"input": user_input, "output": output, "intermediate_steps": steps}

    numbered = call("create_invoice_no_tool", quo_no)
    inv_no = numbered.get("invoice_no") if isinstance(numbered, dict) else None
    if not inv_no:
        return None
    payload = {"invoice_no": inv_no, "quotation_no": quo_no,
               "items": [i.model_dump() if hasattr(i, "model_dump") else i for i in items]}
    for key, field in (("client_name", "customer_name"), ("client_address", "customer_address"),
                       ("client_phone", "customer_phone"), ("project_name", "project_name"),
                       ("due_date", "due_date"), ("due_days", "due_days")):
        if extracted_info.get(field):
            payload[key] = extracted_info[field]
    saved = call("create_invoice_in_db", json.dumps(payload, ensure_ascii=False, default=str))
    if not (isinstance(saved, dict) and saved.get("success")):
        return done(f"I couldn't save invoice {inv_no}: {saved}")
    _render(inv_no, steps, session_id, "fixed invoice sequence")
    count = saved.get("items_inserted") or len(items)
    return done(f"Invoice {inv_no} for quotation {quo_no} is ready: {count} item{'s' if count != 1 else ''}, "
                f"total {saved.get('currency') or 'MOP'} {float(saved.get('total_amount') or 0):,.2f}. "
                f"{saved.get('payment_terms') or ''}".strip())


def invoice_crud_handler_node(state: FinanceAgentState):
    progress.step(state.get("session_id"), "node:invoice_crud_handler")
    print("[FINANCE FLOW_INVOKE][invoice_crud_handler_node]")
    if "invoice:view" in (state.get("intents") or []):
        return _show_invoice(state)

    user_input = state.get("user_input", "")
    extracted_info = state.get("extracted_info") or {}
    active_context = state.get("active_context") or {}

    # Inject accumulated context — the scope-confirmed items + client info live
    # here, so the agent must use them instead of re-asking (mirrors the
    # quotation handler).
    rich_input = user_input
    if extracted_info:
        context_str = json.dumps(extracted_info, ensure_ascii=False, default=str)
        rich_input = (
            f"{user_input}\n\n"
            f"[PRE-EXTRACTED CONTEXT]:\n{context_str}\n"
            f"(Use quotation_no above as the source quotation; use items above as the "
            f"invoice line items EXACTLY as given — they are already scope-confirmed by the user; "
            f"use customer_name/customer_address/customer_phone as the client info.)"
        )

    active_quo_no = active_context.get("active_quo_no")
    active_job_no = active_context.get("active_job_no")
    if active_quo_no or active_job_no:
        rich_input += (
            f"\n\n[ACTIVE PAGE] quotation_no={active_quo_no or 'unknown'}, "
            f"job_no={active_job_no or 'unknown'}"
        )

    try:
        response = None
        if "invoice:create" in (state.get("intents") or []):
            response = _create_invoice_fixed(user_input, extracted_info, state.get("session_id"))
        if response is None:
            response = invoke_react_agent(tools=invoice_crud_tools, user_input=rich_input,
                                          session_id=state.get("session_id"))
        response = _render_if_skipped(response, state.get("session_id"))

        render_result = _find_render_result(response.get("intermediate_steps"))
        return {
            "index": state.get("index", 0) + 1,
            "handler_result": response,
            "attached_document": _build_attached_document(render_result),
        }

    except Exception as e:
        print(f"❌ ERROR in invoice_crud_handler_node: {e}")
        import traceback
        traceback.print_exc()
        return {
            "index": state.get("index", 0) + 1,
            "handler_result": {
                "output": f"Error processing invoice request: {e}",
                "intermediate_steps": [],
            },
        }
