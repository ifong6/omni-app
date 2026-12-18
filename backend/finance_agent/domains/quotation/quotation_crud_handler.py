import json
import logging
import re

from pydantic import BaseModel, Field

from langchain_core.tools import Tool

from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.domains.quotation.quotation_crud_tools import quotation_crud_tools
from finance_agent.services.invoke_react_agent import invoke_react_agent
from finance_agent.domains.quotation.utils.format_quotation_response import (
    format_quotation_response,
    print_quotation_request
)
from util_services import progress, language, entity_memory
from util_services.llm_wrapper import invoke_llm, workflow_model
from util_services.prompt_registry import get_prompt
from langchain_core.agents import AgentAction
from storage.tinydb_quotation_store import quotation_db

logger = logging.getLogger(__name__)


def _build_attached_document(formatted_response: dict) -> dict | None:
    """Shape the rendered template into the attached_document contract the
    frontend chat expects ({id, name, doc_type, jsx_code, data})."""
    rendered = formatted_response.get("rendered_document")
    if not rendered or not rendered.get("jsx_code"):
        return None

    quotation_no = rendered.get("quotation_no") or formatted_response.get("quotation_no") or "quotation"
    return {
        "id": quotation_no,
        "name": f"{quotation_no} Quotation",
        "doc_type": rendered.get("doc_type", "quotation"),
        "jsx_code": rendered["jsx_code"],
        "data": rendered.get("data") or {},
    }


class _Signers(BaseModel):
    customer_signer: str | None = Field(default=None, description="Who signs for the client, as the user said it; "
                                        "null when not said.")
    company_signer: str | None = Field(default=None, description="Who signs for us (title and/or name), as the "
                                       "user said it; null when not said.")
    other_changes: bool = Field(default=False, description="True when the words ALSO ask for something besides "
                                "who signs (items, prices, units, remarks, client details …).")


# Cheap gate before asking the model: the user mentioned signing at all.
_MENTIONS_SIGNING = re.compile(r"(簽|签|signator|signed by|\bsign)", re.I)


def _signers_said(users_words: str) -> tuple[dict, bool]:
    """({customer_signer?, company_signer?}, other_changes) — who the user said signs the
    quotation (omni-staged.yaml -> finance.signers), and whether the words also ask for
    other changes. ({}, True) when signing isn't mentioned at all."""
    if not _MENTIONS_SIGNING.search(users_words or ""):
        return {}, True
    try:
        found = invoke_llm(get_prompt("finance.signers", request=users_words), _Signers, llm_model=workflow_model())
    except Exception:
        logger.warning("[quotation] signer extraction failed", exc_info=True)
        return {}, True
    said = {k: v.strip() for k in ("customer_signer", "company_signer")
            if isinstance(v := getattr(found, k), str) and v.strip()}
    if said:
        print(f"  [SIGNERS] said: {said} (other changes too: {found.other_changes})")
    return said, bool(found.other_changes)


def _run_tool(name: str, tool_input, steps: list, session_id: str | None, why: str):
    """Call one quotation tool in code, recording it like an agent step."""
    tools = {t.name: t for t in quotation_crud_tools}
    progress.step(session_id, f"tool:{name}")
    token = language.set_active_session(session_id)
    try:
        raw = tools[name].invoke(tool_input)
        entity_memory.capture(session_id, raw)
    except Exception as exc:
        raw = f"Tool error: {exc}"
    finally:
        language.reset_active_session(token)
    print(f"  [FIXED] {name}({str(tool_input)[:120]}) -> {str(raw)[:160]}")
    steps.append((AgentAction(tool=name, tool_input=tool_input, log=why), raw))
    return raw


def _signer_note(result) -> str:
    """The signer tool's result, as a sentence for the create reply."""
    text = str(result)
    return (" Signature captions set: " + text.split("; they now read: ", 1)[1]
            if text.startswith("Successfully updated") and "; they now read: " in text else "")


def _create_quotation_fixed(user_input: str, extracted_info: dict, session_id: str | None,
                            users_words: str = "") -> dict | None:
    """STEP 2 -> 5 of quotation creation in code, when the job is resolved and the
    info extractor already structured the items. A small model choosing tools one
    by one for this fixed order re-did or skipped steps. Returns an agent-shaped
    result ({input, output, intermediate_steps}) for format_quotation_response,
    or None (caller falls back to the ReAct agent) when it doesn't apply."""
    job_no = extracted_info.get("job_no")
    items = extracted_info.get("items")
    if not job_no or not items:
        return None
    tools = {t.name: t for t in quotation_crud_tools}
    steps: list = []

    def call(name: str, tool_input: str):
        progress.step(session_id, f"tool:{name}")
        token = language.set_active_session(session_id)
        try:
            raw = tools[name].invoke(tool_input)
            entity_memory.capture(session_id, raw)
        except Exception as exc:  # report like the agent would
            raw = f"Tool error: {exc}"
        finally:
            language.reset_active_session(token)
        print(f"  [FIXED] {name}({str(tool_input)[:120]}) -> {str(raw)[:200]}")
        steps.append((AgentAction(tool=name, tool_input=tool_input, log="fixed quotation sequence"), raw))
        return raw

    def done(output: str) -> dict:
        return {"input": user_input, "output": output, "intermediate_steps": steps}

    numbered = call("create_quotation_no_tool", job_no)
    if not isinstance(numbered, dict) or not numbered.get("quotation_no"):
        return None   # let the agent deal with it
    quo_no = numbered["quotation_no"]

    info = call("extract_quotation_info_tool", json.dumps({
        "user_input": user_input,
        "client_info": {
            "name": extracted_info.get("customer_name") or "",
            "address": extracted_info.get("customer_address") or "",
            "phone": extracted_info.get("customer_phone") or "",
        },
        "quotation_no": quo_no,
        "items": items,
        "project_name": extracted_info.get("project_name") or "",
    }, ensure_ascii=False, default=str))
    if not hasattr(info, "model_dump"):
        return done(f"I couldn't prepare quotation {quo_no}: {info}")

    saved = call("create_quotation_in_db", json.dumps({
        "extracted_info": info.model_dump(),
        "quotation_no": quo_no,
        "revision_str": numbered.get("revision_str") or "00",
        "job_no": numbered.get("job_no") or job_no,
    }, ensure_ascii=False, default=str))
    if not (isinstance(saved, dict) and saved.get("success")):
        return done(f"I couldn't save quotation {quo_no}: {saved}")

    signers, _ = _signers_said(users_words or user_input)
    signed_note = ""
    if signers:
        signed_note = _signer_note(call("update_quotation_signer_tool",
                                        json.dumps({"quo_no": quo_no, **signers}, ensure_ascii=False)))
    call("fill_and_render_quotation_tool", quo_no)
    count = len(info.project_items)
    return done(
        f"Quotation {quo_no} for job {job_no} is ready: {count} item{'s' if count != 1 else ''}, "
        f"total {info.currency} {float(info.total_amount):,.2f}.{signed_note}"
    )


def _record(name: str, tool_input, raw, steps: list, session_id: str | None) -> None:
    """Record a (non-quotation) tool call made in code like an agent step."""
    entity_memory.capture(session_id, raw)
    print(f"  [FIXED] {name}({str(tool_input)[:120]}) -> {str(raw)[:160]}")
    steps.append((AgentAction(tool=name, tool_input=tool_input, log="copy quotation"), raw))


def _copy_quotation(state: FinanceAgentState, user_input: str) -> dict:
    """quotation:copy, after the user confirmed the draft (info_extractor ran the
    questions): new job -> quotation number -> items -> document props -> render.
    Every write happens here, only once confirmed."""
    from datetime import date
    from finance_agent.domains.job_list.tools.create_job_number_tool import create_job_number_tool
    from finance_agent.domains.job_list.tools.create_job_tool import create_job_tool
    from finance_agent.services import quotation_copy as qc
    from finance_agent.utils.constants import QuotationStatus
    from storage.tinydb_job_store import job_db
    from storage.tinydb_quotation_store import quotation_db

    session_id = state.get("session_id")
    steps: list = []

    def done(output: str) -> dict:
        return {"input": user_input, "output": output, "intermediate_steps": steps}

    source_quo_no = state.get("copy_source_quo_no")
    if not state.get("copy_confirmed") or not state.get("copy_draft") or not source_quo_no:
        return done("Cancelled — nothing was created (no job or quotation).")
    draft = qc.CopyDraft(**state["copy_draft"])
    if not draft.items:
        return done("Nothing was created: the copy has no line items left.")
    source_rows = quotation_db.find_items_by_quo_no(source_quo_no)
    source_job = job_db.find_by_job_no(source_rows[0].get("job_no")) if source_rows else None
    # The title decides the job type; the copied job's type is the fallback.
    job_type = (source_job or {}).get("job_type") or "unknown"

    # 1. New job
    progress.step(session_id, "tool:create_job_number_tool")
    arg = json.dumps([{"job_type": job_type, "job_title": draft.job_title}], ensure_ascii=False)
    raw = create_job_number_tool(arg)
    _record("create_job_number_tool", arg, raw, steps, session_id)
    numbers = (json.loads(raw).get("job_numbers") or []) if isinstance(raw, str) else []
    if not numbers:
        return done(f"I couldn't number the new job: {raw}")
    progress.step(session_id, "tool:create_job_tool")
    arg = json.dumps({"job_type": job_type, "job_title": draft.job_title, "client": draft.client_name,
                      "job_no": numbers[0]}, ensure_ascii=False)
    token = language.set_active_session(session_id)
    try:
        raw = create_job_tool(arg)
    finally:
        language.reset_active_session(token)
    _record("create_job_tool", arg, raw, steps, session_id)
    job = json.loads(raw)
    if not job.get("success") or not job.get("job_no"):
        return done(f"I couldn't create the new job: {job.get('message') or raw}")
    job_no = job["job_no"]

    # 2. Quotation number on the new job
    numbered = _run_tool("create_quotation_no_tool", job_no, steps, session_id, "copy quotation")
    if not isinstance(numbered, dict) or not numbered.get("quotation_no"):
        return done(f"Job {job_no} was created, but I couldn't number its quotation: {numbered}")
    quo_no = numbered["quotation_no"]

    # 3. Items (one record per item, like create_quotation_in_db) + document props
    total = round(sum(qc.amount(i) for i in draft.items), 2)
    revision = str(int(numbered.get("revision_str") or "0"))
    quotation_db.insert_items([
        {
            "quo_no": quo_no, "job_no": job_no, "status": QuotationStatus.CREATED.value,
            "date_issued": date.today().isoformat(),
            "client_name": draft.client_name, "client_address": draft.client_address,
            "client_phone": draft.client_phone, "project_name": draft.job_title,
            "project_item_description": qc.item_text(no, item), "sub_amount": qc.amount(item),
            "total_amount": total, "currency": draft.currency, "revision": revision,
            "quantity": float(item.quantity), "unit": item.unit,
        }
        for no, item in enumerate(draft.items, start=1)
    ])
    props = qc.copied_props(source_quo_no, draft)
    if props:
        quotation_db.set_overrides(quo_no, props)

    # 4. Render for the chat
    _run_tool("fill_and_render_quotation_tool", quo_no, steps, session_id, "copy quotation")
    count = len(draft.items)
    return done(
        f"Created job {job_no} ({draft.job_title}, client {draft.client_name}) and quotation {quo_no} copied "
        f"from {source_quo_no}: {count} item{'s' if count != 1 else ''}, total {draft.currency} {total:,.2f}."
    )


def _delete_quotation(quo_no: str | None, confirmed: bool | None) -> dict:
    """Delete a quotation after the user confirmed it (info_extractor asks).
    Same rule as the app's delete button: refused while an invoice was issued
    from it."""
    def done(output: str) -> dict:
        return {"input": "", "output": output, "intermediate_steps": []}
    if not quo_no:
        return done("I couldn't tell which quotation to delete — please name the client or project.")
    if not confirmed:
        return done(f"NOT deleted: when asked to confirm, the user answered no, so quotation {quo_no} "
                    f"was kept exactly as it was. Nothing was deleted or changed.")
    from api.services.dashboard_service import delete_dashboard_quotation
    result = delete_dashboard_quotation(quo_no)
    if result.get("error"):
        return done(result["error"])
    print(f"  [FIXED] deleted quotation {quo_no}")
    return done(f"Deleted quotation {quo_no}.")


def _with_extracted_items(tools: list, extracted_info: dict) -> list:
    """Hand the info extractor's structured line items to STEP 3
    (extract_quotation_info_tool) directly. The agent tends to summarise the
    request when it calls the tool ("include provided line items…"), which drops
    the items; supplying them here keeps every item, quantity and price."""
    items = extracted_info.get("items")
    if not items:
        return tools
    extras = {"items": items, "project_name": extracted_info.get("project_name") or ""}

    def wrap(tool):
        if tool.name != "extract_quotation_info_tool":
            return tool
        original = tool.func

        def run(tool_input):
            try:
                params = json.loads(tool_input) if isinstance(tool_input, str) else dict(tool_input or {})
            except (ValueError, TypeError):
                params = {"user_input": str(tool_input)}
            if isinstance(params, dict):
                for key, value in extras.items():
                    params.setdefault(key, value)
                if not params.get("project_name"):
                    params["project_name"] = extras["project_name"]
            return original(json.dumps(params, ensure_ascii=False, default=str))

        return Tool(name=tool.name, func=run, description=tool.description)

    return [wrap(t) for t in tools]


_WRITE_TOOLS = ("update_quotation_tool", "add_quotation_item_tool", "update_quotation_remarks_tool",
                "update_quotation_signer_tool")
_FAILED_OUTPUT = ("I couldn't complete", "I couldn't finish", "Max iterations", "Agent reasoning failed")


def _norm(text: str) -> str:
    return re.sub(r"[\s，,。.；;：:、（）()「」]", "", text or "")


class _AddTracker:
    """New line items this request asks for vs what is actually in the database.

    `expected` comes from the user's own words (第X項 parsed in code) cross-checked
    with the model's list of new items; the database is the ground truth for what
    was saved — never the agent's own claim."""

    def __init__(self, quo_no: str, expected: list[tuple[int, str]], before_ids: set):
        self.quo_no, self.expected, self.before_ids = quo_no, expected, before_ids

    def _new_rows(self) -> list[dict]:
        from storage.tinydb_quotation_store import quotation_db
        return [r for r in quotation_db.find_items_by_quo_no(self.quo_no) if r.get("id") not in self.before_ids]

    def saved(self) -> list[str]:
        return [(str(r.get("project_item_description") or "").splitlines() or [""])[0] for r in self._new_rows()]

    def missing(self) -> list[tuple[int, str]]:
        heads = [_norm(h) for h in self.saved()]
        short = len(self.expected) - len(heads)
        if short <= 0:
            return []
        unmatched = [(no, h) for no, h in self.expected
                     if not any(_norm(h) and x and (_norm(h) in x or x in _norm(h)) for x in heads)]
        return unmatched if len(unmatched) == short else self.expected[len(heads):]

    @staticmethod
    def _names(items: list[tuple[int, str]]) -> str:
        return "、".join(f"第{no}項 {h}" for no, h in items)

    def note(self) -> str:
        """Appended to every add result so the agent checks itself before rendering."""
        missing = self.missing()
        if missing:
            return (f"\nCHECK: the request lists {len(self.expected)} new item(s): {self._names(self.expected)}. "
                    f"Saved so far: {len(self.saved())}. STILL TO ADD: {self._names(missing)} — add them now "
                    f"with ONE add_quotation_item_tool call (items), before rendering.")
        return (f"\nCHECK: all {len(self.expected)} new item(s) the request lists are SAVED. Next: call "
                f"fill_and_render_quotation_tool with {self.quo_no}, then final_answer naming exactly these items.")

    def retry_directive(self) -> str:
        return (f"\n\nCHECK FAILED — the database shows these new items were NOT added to {self.quo_no}: "
                f"{self._names(self.missing())}. Items already saved in this request (do NOT add them again): "
                f"{'、'.join(self.saved()) or 'none'}. Add ONLY the missing ones now, with ONE "
                f"add_quotation_item_tool call (items, taking their details from the request above), then call "
                f"fill_and_render_quotation_tool and give your final answer.")

    def finalize(self, response: dict, retried: bool) -> dict:
        from storage.tinydb_quotation_store import quotation_db
        missing, saved = self.missing(), self.saved()
        rows = quotation_db.find_items_by_quo_no(self.quo_no)
        total = f"{rows[0].get('currency') or ''} {float(rows[0].get('total_amount') or 0):,.2f}".strip() if rows else ""
        if missing:
            print(f"  [CHECK] {self.quo_no}: still missing {self._names(missing)} after retries")
            output = (f"Added {len(saved)} of the {len(self.expected)} new items to quotation {self.quo_no}"
                      + (f" ({'、'.join(saved)})" if saved else "") + f"; the total is now {total}. "
                      f"NOT added (tell the user plainly, and ask them to send these again): {self._names(missing)}.")
            return {**response, "output": output}
        if saved:
            # State what THIS request saved, from the database — the agent's own wording can be
            # off (after a retry it only covers the retry; after "I don't see item 5" it said
            # "already added" because an earlier reply claimed so).
            output = (f"Just now added {len(saved)} new item(s) to quotation {self.quo_no}: {'、'.join(saved)}; "
                      f"the total is now {total}.")
            return {**response, "output": output}
        return response


def _once_per_item(tools: list, writes: list, tracker: "_AddTracker | None" = None) -> list:
    """Wrap the quotation write tools so each item is changed at most once per
    request. The agent tended to re-apply a saved change with slightly different
    text (dropping a character) until it ran out of steps. New items are tracked
    per heading, so a retry that re-sends a saved item never adds it twice.
    Successful writes are appended to `writes` as (quo_ref, result)."""
    done: dict = {}
    added: set = set()   # normalised headings of items added in this request

    def wrap(tool):
        if tool.name not in _WRITE_TOOLS:
            return tool
        original = tool.func

        def run(tool_input):
            try:
                params = json.loads(tool_input) if isinstance(tool_input, str) else dict(tool_input or {})
            except (ValueError, TypeError):
                params = {}
            if not isinstance(params, dict):
                params = {}
            quo_ref = params.get("quo_no") or params.get("job_no") or ""
            next_step = (f"call fill_and_render_quotation_tool with {quo_ref or 'the quotation number'}, "
                         f"then give your final_answer.")
            if tool.name == "add_quotation_item_tool":
                listed = isinstance(params.get("items"), list)
                entries = [e for e in (params["items"] if listed else [params]) if isinstance(e, dict)]
                head = lambda e: _norm((str(e.get("heading") or e.get("project_item_description") or "")
                                        .splitlines() or [""])[0])
                fresh = [e for e in entries if head(e) not in added]
                if not fresh:
                    return ("Not run: these items were already added in this request and are SAVED. "
                            "Do not add them again." + (tracker.note() if tracker else f" Next: {next_step}"))
                call_input = (json.dumps({**{k: v for k, v in params.items() if k != "items"}, "items": fresh},
                                         ensure_ascii=False) if listed else tool_input)
                result = original(call_input)
                text = str(result)
                if text.startswith("Added line item"):
                    added.update(head(e) for e in fresh)
                    writes.append((quo_ref, text))
                    return text + (tracker.note() if tracker else
                                   f"\nSAVED. If the request asks for other changes, make them; otherwise {next_step}")
                return result

            key = (tool.name, str(params.get("item_id") or params.get("item_description") or "*all items*"))
            if key in done:
                return (f"Not run: this item was already changed in this request and is SAVED "
                        f"(result above). Do not change it again. Next: {next_step}")
            result = original(tool_input)
            text = str(result)
            if text.startswith("Successfully updated"):
                done[key] = text
                writes.append((quo_ref, text))
                return text + f"\nSAVED. If the request asks for other changes, make them; otherwise {next_step}"
            return result

        return Tool(name=tool.name, func=run, description=tool.description)

    return [wrap(t) for t in tools]


def _finish_writes(response: dict, writes: list, session_id: str | None) -> dict:
    """After changes were saved: make sure the refreshed document is rendered
    (the chat shows it) and that the reply never says the request failed."""
    from storage.tinydb_quotation_store import quotation_db
    quo_no = next((quotation_db.resolve_quo_no(ref) for ref, _ in writes if ref), None)
    if not quo_no:
        return response
    steps = list(response.get("intermediate_steps") or [])
    rendered = any(
        getattr(action, "tool", "") == "fill_and_render_quotation_tool"
        and isinstance(result, dict) and result.get("success")
        for action, result in steps
    )
    if not rendered:
        render = next(t for t in quotation_crud_tools if t.name == "fill_and_render_quotation_tool")
        progress.step(session_id, "tool:fill_and_render_quotation_tool")
        token = language.set_active_session(session_id)
        try:
            raw = render.invoke(quo_no)
            entity_memory.capture(session_id, raw)
        except Exception as exc:
            raw = f"Tool error: {exc}"
        finally:
            language.reset_active_session(token)
        steps.append((AgentAction(tool="fill_and_render_quotation_tool", tool_input=quo_no,
                                  log="render after saved changes"), raw))
        print(f"  [FIXED] fill_and_render_quotation_tool({quo_no}) after saved changes")
    output = str(response.get("output") or "")
    if not output or output.startswith(_FAILED_OUTPUT):
        rows = quotation_db.find_items_by_quo_no(quo_no)
        total = rows[0].get("total_amount") if rows else None
        currency = rows[0].get("currency") if rows else ""
        # A remarks / signature-caption write already says what it saved, in full.
        said = next((text for _, text in reversed(writes)
                     if "the remarks of" in text or "the signature captions of" in text), None)
        output = said.split("\nSAVED.")[0] if said else (
            f"Saved {len(writes)} change{'s' if len(writes) != 1 else ''} to quotation {quo_no}"
            + (f"; the total is now {currency} {float(total):,.2f}." if total is not None else "."))
    return {**response, "output": output, "intermediate_steps": steps}


def _confirm_created(response: dict) -> dict:
    """The agent saved and rendered the quotation (fallback path): say so in fixed words.
    Its own last words can be wrong — after finishing it once repeated a step, and the
    loop guard answered "I didn't have all the details" for a quotation that was ready."""
    steps = list(response.get("intermediate_steps") or [])
    saved = next((result for action, result in reversed(steps)
                  if getattr(action, "tool", "") == "create_quotation_in_db"
                  and isinstance(result, dict) and result.get("success") and result.get("quotation_no")), None)
    rendered = any(getattr(action, "tool", "") == "fill_and_render_quotation_tool" for action, _ in steps)
    if not saved or not rendered:
        return response
    quo_no = saved["quotation_no"]
    rows = quotation_db.find_items_by_quo_no(quo_no)
    if not rows:
        return response
    first = rows[0]
    total = float(str(first.get("total_amount") or 0).replace(",", "") or 0) \
        or sum(float(str(r.get("sub_amount") or 0).replace(",", "") or 0) for r in rows)
    count = len(rows)
    return {**response, "output": (
        f"Quotation {quo_no} for job {first.get('job_no')} is ready: {count} item{'s' if count != 1 else ''}, "
        f"total {first.get('currency') or 'MOP'} {total:,.2f}.")}


def _apply_signers_after_create(response: dict, users_words: str, session_id: str | None) -> dict:
    """The agent created the quotation (fallback path): set the signers the user named,
    then re-render so the attached document shows them."""
    steps = list(response.get("intermediate_steps") or [])
    created = next((result.get("quotation_no") for action, result in reversed(steps)
                    if getattr(action, "tool", "") == "create_quotation_in_db"
                    and isinstance(result, dict) and result.get("success")), None)
    signers = _signers_said(users_words)[0] if created else {}
    if not signers:
        return response
    raw = _run_tool("update_quotation_signer_tool", json.dumps({"quo_no": created, **signers}, ensure_ascii=False),
                    steps, session_id, "signers named on create")
    _run_tool("fill_and_render_quotation_tool", created, steps, session_id, "render after signers")
    return {**response, "output": str(response.get("output") or "") + _signer_note(raw),
            "intermediate_steps": steps}


def _update_signers(quo_no: str, user_input: str, session_id: str | None) -> tuple[dict | None, str | None]:
    """Who signs an existing quotation is a plain field change — done in code, not by
    the agent (it looped on lookups and never reached the tool).
    Returns (response, saved_text): a finished response when signing was the whole
    request; otherwise (None, saved_text) so the agent makes the other changes."""
    signers, other = _signers_said(user_input)
    if not signers:
        return None, None
    steps: list = []
    raw = _run_tool("update_quotation_signer_tool", json.dumps({"quo_no": quo_no, **signers}, ensure_ascii=False),
                    steps, session_id, "signers named on update")
    text = str(raw)
    if not text.startswith("Successfully updated"):
        return None, None
    if other:
        return None, text
    _run_tool("fill_and_render_quotation_tool", quo_no, steps, session_id, "render after signers")
    return {"input": user_input, "output": text, "intermediate_steps": steps}, text


def _show_quotation(quo_no: str | None, user_input: str, session_id: str | None) -> dict:
    """quotation:view — render the quotation so the chat attaches it. Read-only."""
    from storage.tinydb_quotation_store import quotation_db
    rows = quotation_db.find_items_by_quo_no(quo_no) if quo_no else []
    if not rows:
        return {"input": user_input, "intermediate_steps": [],
                "output": "I couldn't tell which quotation to show. Which client, project or quotation number is it?"}
    steps: list = []
    _run_tool("fill_and_render_quotation_tool", quo_no, steps, session_id, "show the quotation")
    first = rows[0]
    total = first.get("total_amount")
    money = f"{first.get('currency') or ''} {float(total):,.2f}".strip() if total is not None else ""
    return {"input": user_input, "intermediate_steps": steps,
            "output": (f"Shown below (the user asked to see it; nothing was changed): quotation {quo_no} for "
                       f"{first.get('client_name') or ''} — {first.get('project_name') or ''}, {len(rows)} item(s)"
                       + (f", total {money}." if money else "."))}


def _target_quo_no(extracted_info: dict, active_context: dict) -> str | None:
    from storage.tinydb_quotation_store import quotation_db
    ref = (extracted_info.get("quotation_no") or active_context.get("active_quo_no")
           or extracted_info.get("job_no") or active_context.get("active_job_no"))
    return quotation_db.resolve_quo_no(ref) if ref else None


def _add_tracker(state: FinanceAgentState, extracted_info: dict, active_context: dict) -> _AddTracker | None:
    """Expected new items for an "add items" request, or None for any other request.

    Two independent counts: the 第X項 the user said (parsed in code) and the model's
    own list of new items (finance.item_units — also covers unnumbered items).
    The longer list wins, so an item is never silently dropped."""
    if "quotation:update" not in (state.get("intents") or []):
        return None
    from finance_agent.nodes.info_extractor import _ADDING_ITEMS, _llm_items, _units_said
    from storage.tinydb_quotation_store import quotation_db
    transcript = state.get("request_transcript") or [f"User: {state.get('user_input') or ''}"]
    request = transcript[0][len("User: "):] if transcript[0].startswith("User: ") else transcript[0]
    if not (_ADDING_ITEMS.search(request) or _ADD_INTO.search(request)):
        return None
    quo_no = _target_quo_no(extracted_info, active_context)
    if not quo_no:
        return None
    rows = quotation_db.find_items_by_quo_no(quo_no)
    before = len(rows)
    said = []
    for no, h, _ in _units_said(request):   # "沒有看見第五項…再把第五項加到" names 第五項 twice
        if no > before and no not in {n for n, _ in said}:
            said.append((no, h))
    llm = []
    for n, item in enumerate(_llm_items(request), start=1):
        heading = (item.heading or "").strip()
        no = item.number or before + n
        if heading and no > before:
            llm.append((no, heading))
    names = dict(llm)
    history = str(state.get("conversation_history") or "").strip()
    if said and history and history != "(No previous messages)":
        # "再把第五項加到報價單": the item itself was described earlier — name it from there.
        earlier = {i.number: (i.heading or "").strip() for i in _llm_items(f"{history}\nUser: {request}")
                   if i.number and (i.heading or "").strip()}
        names = {**earlier, **names}
    expected = llm if len(llm) > len(said) else [(no, names.get(no) or h) for no, h in said]
    if not expected:
        return None
    print(f"  [CHECK] {quo_no}: request adds {len(expected)} item(s) "
          f"(said {len(said)}, model {len(llm)}): {_AddTracker._names(expected)}")
    return _AddTracker(quo_no, expected, {r.get("id") for r in rows})


_MAX_ADD_RETRIES = 2
# Remarks: the user must SAY whether the new points replace or join the existing ones.
_SAYS_REPLACE = re.compile(r"(取代|覆蓋|覆盖|換成|换成|替換|替换|只要|只保留|刪除原|删除原|刪走|删走|唔要原|不要原|\breplace|\boverwrite)", re.I)
_SAYS_APPEND = re.compile(r"(加上|加多|加埋|加在|加入|加到|補充|补充|再加|保留原|\badd\b|\bappend|\bkeep\b)", re.I)


def _remarks_mode_as_said(tools: list, request_text: str, asked: list) -> list:
    """Drop update_quotation_remarks_tool's mode unless the user's own words chose it —
    the tool then changes nothing and the agent asks "add to or replace?"."""
    def wrap(tool):
        if tool.name != "update_quotation_remarks_tool":
            return tool
        original = tool.func

        def run(tool_input):
            try:
                params = json.loads(tool_input) if isinstance(tool_input, str) else dict(tool_input or {})
            except (ValueError, TypeError):
                return original(tool_input)
            mode = str(params.get("mode") or "").lower()
            said = ((mode == "replace" and _SAYS_REPLACE.search(request_text))
                    or (mode == "append" and _SAYS_APPEND.search(request_text)))
            if mode and not said:
                print(f"  [CHECK] remarks mode '{mode}' not said by the user — asking first")
                params.pop("mode", None)
            result = original(json.dumps(params, ensure_ascii=False))
            if str(result).startswith("NEEDS THE USER'S CHOICE"):
                asked.append(str(result))
            return result

        return Tool(name=tool.name, func=run, description=tool.description)

    return [wrap(t) for t in tools]
# Follow-ups that put an item (described earlier) into the quotation: "再把第五項加到報價單".
_ADD_INTO = re.compile(r"(加到|加入|加返|補回|补回|放入|\badd\b.*\bto\b)", re.I)


def quotation_crud_handler_node(state: FinanceAgentState):
    progress.step(state.get("session_id"), "node:quotation_crud_handler")
    print("[FINANCE FLOW_INVOKE][quotation_crud_handler_node]")

    user_input = state.get("user_input", "")
    extracted_info = state.get("extracted_info") or {}
    active_context = state.get("active_context") or {}

    # Print request for logging/debugging (server-side only)
    print_quotation_request(user_input)

    # Inject accumulated context so the agent keeps the original project/items
    # even when user_input is just a clarification reply (mirrors job_crud_handler).
    # After a clarification, user_input is only the latest reply ("skip"); the
    # actual instructions are in the first message. Give the agent all of it.
    transcript = state.get("request_transcript") or []
    rich_input = user_input
    if len(transcript) > 1:
        rich_input = (
            "The user's request, with the questions asked and their replies (do what the "
            "request asks; the replies only answer the questions):\n" + "\n".join(transcript)
        )
    history = str(state.get("conversation_history") or "").strip()
    if history and history != "(No previous messages)":
        rich_input = (
            f"Earlier conversation (oldest first) — the user may refer to it, e.g. \"再把第五項加到報價單\" "
            f"means the 第五項 described earlier: use ITS heading, points, price and unit from there, and "
            f"never re-add an item the quotation already has:\n{history}\n\n"
            f"Current request:\n{rich_input}"
        )
    if extracted_info:
        context_str = json.dumps(extracted_info, ensure_ascii=False, default=str)
        rich_input = (
            f"{rich_input}\n\n"
            f"[PRE-EXTRACTED CONTEXT]:\n{context_str}\n"
            f"(Use customer_name/customer_address/customer_phone above as the client_info; "
            f"use items for the quotation line items.)"
        )
        # When the job is already resolved (info_extractor picked it, possibly via
        # a "which project?" disambiguation), the agent MUST NOT look it up again —
        # the client can map to several jobs and a fresh lookup would loop.
        job_no = extracted_info.get("job_no")
        update_quo_no = None
        if "quotation:update" in (state.get("intents") or []):
            from storage.tinydb_quotation_store import quotation_db
            update_quo_no = (extracted_info.get("quotation_no") or active_context.get("active_quo_no")
                             or (quotation_db.resolve_quo_no(job_no) if job_no else None))
        if update_quo_no:
            # Updating: the quotation is already found — no job lookup, no creation steps.
            rich_input += (
                f"\n\nIMPORTANT: The quotation to change is ALREADY resolved: {update_quo_no}. This is an "
                f"UPDATE — do NOT create a quotation number, extract or create a new quotation, and do NOT look "
                f"up a job or client. Call find_quotation_items_by_quo_no(\"{update_quo_no}\") ONCE (never again — its result is above), then make the "
                f"requested change(s) on {update_quo_no}: new items with ONE add_quotation_item_tool call listing "
                f"ALL of them in items; changes to existing items with update_quotation_tool; remarks with "
                f"update_quotation_remarks_tool; who signs it (簽名 / 簽署人 captions) with update_quotation_signer_tool."
            )
        elif job_no:
            # The whole remaining sequence, not just the first step: with only
            # "your FIRST action must be STEP 2" the model kept re-doing STEP 2.
            rich_input += (
                f"\n\nIMPORTANT: The job number is ALREADY resolved: {job_no}. "
                f"Do NOT call get_job_no_by_project_name_tool or "
                f"get_job_no_by_client_name_tool. Do the remaining steps in order, each ONCE: "
                f'STEP 2 create_quotation_no_tool("{job_no}") -> STEP 3 extract_quotation_info_tool '
                f"-> STEP 4 create_quotation_in_db -> STEP 5 fill_and_render_quotation_tool. "
                f"Look at \"Steps taken so far\": a step that already has a Result is DONE — "
                f"go on to the next one; never call a finished step again."
            )
        else:
            rich_input += (
                f"\n\n(No job_no yet — use project_name to look it up first.)"
            )

    # The quotation/job the user is currently viewing. Use it as the target
    # quo_no/job_no for updates when the user didn't name one in the message.
    active_quo_no = active_context.get("active_quo_no")
    active_job_no = active_context.get("active_job_no")
    if active_quo_no or active_job_no:
        rich_input += (
            f"\n\n[ACTIVE PAGE] quotation_no={active_quo_no or 'unknown'}, "
            f"job_no={active_job_no or 'unknown'} — if the user asks to update/modify "
            f"a quotation without naming one, use this quotation_no (or job_no) as the target."
        )

    # Creating a quotation for a resolved job with already-structured items is a
    # fixed sequence (number -> items -> save -> render): run it directly. The
    # ReAct agent handles everything else (updates, unresolved job, …).
    response = None
    transcript = state.get("request_transcript") or [f"User: {user_input}"]
    users_words = "\n".join(line for line in transcript if line.startswith("User:")) or user_input
    creating = "quotation:create" in (state.get("intents") or [])
    if "quotation:copy" in (state.get("intents") or []):
        response = _copy_quotation(state, user_input)
        creating = False
    elif "quotation:delete" in (state.get("intents") or []):
        response = _delete_quotation(extracted_info.get("quotation_no"), state.get("delete_confirmed"))
        creating = False
    elif "quotation:view" in (state.get("intents") or []):
        response = _show_quotation(extracted_info.get("quotation_no") or _target_quo_no(extracted_info, active_context),
                                   user_input, state.get("session_id"))
        creating = False
    elif creating:
        response = _create_quotation_fixed(user_input, extracted_info, state.get("session_id"), users_words)
        creating = response is None   # the fixed path already set the signers
    signers_saved = None
    if "quotation:update" in (state.get("intents") or []) and response is None:
        target = _target_quo_no(extracted_info, active_context)
        if target:
            response, signers_saved = _update_signers(target, user_input, state.get("session_id"))
            if signers_saved and response is None:
                rich_input += (f"\n\nALREADY SAVED — who signs: {signers_saved} Do NOT call "
                               f"update_quotation_signer_tool; make only the other requested change(s).")
    if response is None:
        writes: list = [(_target_quo_no(extracted_info, active_context) or "", signers_saved)] if signers_saved else []
        tracker = _add_tracker(state, extracted_info, active_context)
        asked: list = []   # "add to or replace the remarks?" — the tool's question, if it asked
        tools = _once_per_item(_remarks_mode_as_said(_with_extracted_items(quotation_crud_tools, extracted_info),
                                                     users_words, asked), writes, tracker)
        response = invoke_react_agent(tools=tools, user_input=rich_input, session_id=state.get("session_id"))
        # Self-check against the database: loop back with only the missing items.
        retries = 0
        while tracker and tracker.missing() and retries < _MAX_ADD_RETRIES:
            retries += 1
            print(f"  [CHECK] retry {retries}: missing {tracker._names(tracker.missing())}")
            response = invoke_react_agent(tools=tools, user_input=rich_input + tracker.retry_directive(),
                                          session_id=state.get("session_id"))
        remarks_saved = any("the remarks of" in text for _, text in writes)
        if asked and not remarks_saved:
            # Ask in code, not in the agent's words (it once answered with its own reasoning).
            response = {**response, "output": asked[-1].replace(
                "NEEDS THE USER'S CHOICE — nothing was changed.", "Nothing was changed yet —")}
        if writes:
            response = _finish_writes(response, writes, state.get("session_id"))
        if tracker:
            response = tracker.finalize(response, retried=retries > 0)
        if creating:
            response = _confirm_created(response)
            response = _apply_signers_after_create(response, users_words, state.get("session_id"))

    # Format response and print for logging/debugging (server-side only)
    # This prints detailed logs but returns clean data
    formatted_response = format_quotation_response(response)

    # Return both raw agent response (for final_response_node) and formatted data
    return {
        "index": state.get("index", 0) + 1,
        "handler_result": response,  # Raw agent response with 'output' key
        "quotation_response": formatted_response,  # Clean JSON data for frontend
        "attached_document": _build_attached_document(formatted_response),
    }
