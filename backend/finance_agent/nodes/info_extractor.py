import logging
import re

from finance_agent.state.FinanceAgentState import FinanceAgentState
from finance_agent.state.intent_field_mapping import (
    get_required_fields_for_intents,
    get_field_extraction_instruction,
)
from util_services.llm_wrapper import invoke_llm, workflow_model
from pydantic import BaseModel, create_model, Field
from typing import Any, Literal
from util_services.entity_memory import format_entities
from util_services.prompt_registry import get_prompt
from datetime import date

from finance_agent.services.history_lookup import history_look_up, to_invoice_item, look_up_payment_source
from finance_agent.services.quotation_copy import copy_step
from finance_agent.domains.receipt.utils.amount_to_chinese import amount_to_chinese
from storage.tinydb_job_store import job_db
from storage.tinydb_quotation_store import quotation_db
from util_services import progress, language
from util_services.reply_reader import read_reply

logger = logging.getLogger(__name__)


def info_extractor_node(state: FinanceAgentState):
    progress.step(state.get("session_id"), "node:info_extractor")
    logger.info("[info_extractor_node] Intents: %s", state.get("intents"))

    # A new job + quotation copied from an earlier quotation runs its own
    # human-in-the-loop flow (find source -> new job details -> confirm draft).
    if "quotation:copy" in (state.get("intents") or []):
        return copy_step(state)

    # STEP 1: Read required fields from template_fields (set by resolver node)
    template_fields = state.get("template_fields")

    if template_fields and "user" in template_fields:
        user_fields = template_fields["user"]
        required_fields = list(user_fields.keys())
        logger.info("  [SCHEMA] Using %d user fields from template_fields", len(required_fields))
    else:
        # Fallback: resolver didn't run or produced no result
        intents = state.get("intents") or []
        required_fields = get_required_fields_for_intents(intents)
        user_fields = None
        logger.info("  [FALLBACK] Using %d hardcoded fields", len(required_fields))

    # Fields flagged optional in the resolver are asked once but never block.
    optional_field_names = {
        f for f in required_fields
        if user_fields and isinstance(user_fields.get(f), dict) and user_fields[f].get("optional")
    }

    logger.debug("Required fields: %s", required_fields)

    # STEP 2: Extract from current input + conversation history.
    # A document for a job can be asked for by its job number ("幫 JCP-26-92-1 開報價單"),
    # but the template's fields have no job_no — give the model a place for it, or it
    # files the number as the project name and the job lookup fails. Extract-only:
    # it never makes the clarifier ask for a job number.
    extract_fields = list(required_fields)
    if ({"quotation:create", "invoice:create", "receipt:create"} & set(state.get("intents") or [])
            and "job_no" not in extract_fields):
        extract_fields.append("job_no")
    # A payment deadline the user gives while issuing an invoice (or changing one): extract-only, never
    # asked — without one the invoice gets payment_terms.default_days and the reply says so.
    if {"invoice:create", "invoice:update"} & set(state.get("intents") or []):
        extract_fields += [f for f in ("due_date", "due_days") if f not in extract_fields]
    newly_extracted = extract_info(
        user_input=state.get("user_input"),
        conversation_history=state.get("conversation_history"),
        finance_entities=state.get("finance_entities"),
        messages=state.get("messages"),
        required_fields=extract_fields,
        user_fields=user_fields,
        request_so_far="\n".join(state.get("request_transcript") or []),
    )
    logger.debug("Newly extracted: %s", newly_extracted)

    # STEP 3: Merge with previous extraction
    accumulated_info = merge_extracted_info(state.get("extracted_info") or {}, newly_extracted or {})

    # Seed the identifier from the active page so the user doesn't have to type
    # the quotation/job number they're already looking at.
    active_context = state.get("active_context") or {}
    if not accumulated_info.get("quotation_no") and active_context.get("active_quo_no"):
        accumulated_info["quotation_no"] = active_context["active_quo_no"]
    if not accumulated_info.get("job_no") and active_context.get("active_job_no"):
        accumulated_info["job_no"] = active_context["active_job_no"]

    # On a job's page (or with its number in the request), "change the remarks" means
    # that job's quotation — no need to ask which one.
    if (not accumulated_info.get("quotation_no") and accumulated_info.get("job_no")
            and {"quotation:update", "quotation:delete", "quotation:view"} & set(state.get("intents") or [])):
        from storage.tinydb_quotation_store import quotation_db
        by_job = quotation_db.resolve_quo_no(str(accumulated_info["job_no"]))
        if by_job:
            accumulated_info["quotation_no"] = by_job
            logger.info("[info_extractor] Quotation to change resolved from job %s: %s",
                        accumulated_info["job_no"], by_job)

    # Updating / deleting a quotation: users name the client or project, not the
    # quotation number — resolve it from the whole request (incl. replies).
    if (not accumulated_info.get("quotation_no")
            and {"quotation:update", "quotation:delete", "quotation:view"} & set(state.get("intents") or [])):
        request_text = "\n".join(state.get("request_transcript") or []) or (state.get("user_input") or "")
        found = history_look_up(request_text, active_context, accumulated_info.get("customer_name"))
        if found:
            accumulated_info["quotation_no"] = found["quo_no"]
            logger.info("[info_extractor] Quotation to change resolved by name: %s", found["quo_no"])
        else:
            # A follow-up like "第七項…改為…" names no quotation: use the one this
            # conversation last worked on, else a client / project named earlier.
            recent = _recent_quotation(state.get("session_id"))
            if not recent:
                earlier = history_look_up(str(state.get("conversation_history") or ""), None, None)
                recent = earlier and earlier["quo_no"]
            if recent:
                accumulated_info["quotation_no"] = recent
                logger.info("[info_extractor] Quotation to change taken from this conversation: %s", recent)

    # ── Quotation delete confirmation (human-in-the-loop) ─────────────
    # Deleting can't be undone, so the user confirms the exact quotation first.
    if "quotation:delete" in (state.get("intents") or []) and accumulated_info.get("quotation_no"):
        quo_no = accumulated_info["quotation_no"]
        if state.get("awaiting_delete_confirm"):
            question = _delete_question(quo_no, language.reply_language(state.get("session_id"), state.get("user_input")))
            # Deleting can't be undone: only a clear yes (as the LLM reads it) deletes; no, unclear or a failure keeps it.
            confirmed = read_reply(question, state.get("user_input") or "") == "accept"
            logger.info("[info_extractor] Delete %s confirmed: %s", quo_no, confirmed)
            return {
                "human_clarification_flag": False,
                "missing_fields": None,
                "extracted_info": accumulated_info,
                "awaiting_delete_confirm": False,
                "delete_confirmed": confirmed,
                "clarification_override": None,
            }
        if state.get("delete_confirmed") is None:
            return {
                "human_clarification_flag": True,
                "missing_fields": None,
                "extracted_info": accumulated_info,
                "awaiting_delete_confirm": True,
                "clarification_override": _delete_question(
                    quo_no, language.reply_language(state.get("session_id"), state.get("user_input"))),
            }

    # ── Invoice line-item scope confirmation (human-in-the-loop) ──────
    # Invoices trace the client's quotation for items + client info, then ALWAYS
    # confirm "all vs specific line items" before proceeding.
    intents = state.get("intents") or []
    user_input = state.get("user_input") or ""

    if "invoice:create" in intents and not state.get("invoice_scope_confirmed"):
        if state.get("awaiting_invoice_scope"):
            # Resume: the user replied to "all or specific?" — apply their choice.
            items = accumulated_info.get("items") or []
            accumulated_info["items"] = _parse_invoice_scope(user_input, items)
            logger.info("[info_extractor] Invoice scope confirmed: %d of %d items",
                        len(accumulated_info["items"]), len(items))
            return {
                "human_clarification_flag": False,
                "missing_fields": None,
                "extracted_info": accumulated_info,
                "awaiting_invoice_scope": False,
                "invoice_scope_confirmed": True,
                "clarification_override": None,
            }

        # First pass: resolve the quotation (explicit ref, client name in the
        # message, or active page) and seed its data, then interrupt to confirm scope.
        found = history_look_up(user_input, active_context, accumulated_info.get("customer_name"))
        raw_items = _seed_from_lookup(accumulated_info, found) if found else []
        if found:
            # The handler needs the source quotation (quo_ref, currency defaults)
            accumulated_info["quotation_no"] = found["quo_no"]
        if found and raw_items:
            logger.info("[info_extractor] Confirming invoice scope for %s (%d items)", found["quo_no"], len(raw_items))
            return {
                "human_clarification_flag": True,
                "missing_fields": None,
                "extracted_info": accumulated_info,
                "clarification_override": _build_scope_confirmation(
                    found["quo_no"], accumulated_info, raw_items,
                    language.reply_language(state.get("session_id"), state.get("user_input"))),
                "awaiting_invoice_scope": True,
            }
        # No quotation found → fall through to the normal missing-field clarifier.
    elif "receipt:create" in intents:
        # A receipt acknowledges payment against the client's / job's latest invoice.
        question = _seed_receipt(state, accumulated_info, active_context)
        if question:
            return {
                "human_clarification_flag": True,
                "missing_fields": None,
                "extracted_info": accumulated_info,
                "clarification_override": question,
            }

    # ── Quotation "which job?" disambiguation (human-in-the-loop) ──────
    # A quotation is tied to exactly one job. Resolve it up front (by project
    # title, else by client name) so the crud handler gets a concrete job_no
    # and never loops on the lookup. When a client/project maps to several jobs,
    # interrupt and let the user pick — mirrors the invoice-scope handshake above.
    # These updates get merged into whichever return we take below.
    job_flag_updates: dict = {}
    if "quotation:create" in intents and state.get("job_choice_confirmed") and accumulated_info.get("job_no"):
        # Job already chosen earlier in this request: a later pass (e.g. after a
        # follow-up answer) re-extracts from the text and may overwrite the
        # title / client — the job record stays authoritative.
        job = job_db.find_by_job_no(accumulated_info["job_no"])
        if job:
            _apply_job(accumulated_info, job)
    elif "quotation:create" in intents and not state.get("job_choice_confirmed"):
        if state.get("awaiting_job_choice"):
            # Resume: the user replied to the "which project?" question. Match it
            # against the candidates we showed. Items are asked next (step 2).
            candidates = state.get("job_candidates") or _resolve_job_candidates(accumulated_info)
            chosen = _parse_job_choice(user_input, candidates)
            if chosen:
                _apply_job(accumulated_info, chosen)
                logger.info("[info_extractor] Job chosen: %s (%s)",
                            chosen.get("job_no"), chosen.get("title"))
            job_flag_updates = {
                "awaiting_job_choice": False,
                "job_choice_confirmed": True,
                "clarification_override": None,
                "job_candidates": None,
            }
        else:
            # First pass. An explicitly named client/project takes priority over a
            # job_no seeded from the active page — naming a client means the user
            # is choosing by name, so a multi-job client must be disambiguated.
            named = bool(
                (accumulated_info.get("project_name") or "").strip()
                or (accumulated_info.get("customer_name") or "").strip()
            )
            request_text = "\n".join(state.get("request_transcript") or []) or user_input
            by_number = _job_no_in_text(request_text)
            candidates = [by_number] if by_number else (_resolve_job_candidates(accumulated_info) if named else [])
            if not candidates:
                # The model may leave the title out of a long dictated request;
                # a known job title said word for word still identifies the job.
                said = _job_title_in_text("\n".join(state.get("request_transcript") or []) or user_input)
                if said:
                    candidates = [said]
                    logger.info("[info_extractor] Job title found in the request: %s", said.get("job_no"))
            if len(candidates) >= 2:
                logger.info("[info_extractor] %d candidate jobs — asking which project",
                            len(candidates))
                return {
                    "human_clarification_flag": True,
                    "missing_fields": None,
                    "extracted_info": accumulated_info,
                    "clarification_override": _build_job_choice_question(candidates),
                    "awaiting_job_choice": True,
                    "job_candidates": candidates,
                }
            elif len(candidates) == 1:
                _apply_job(accumulated_info, candidates[0])
                job_flag_updates = {"job_choice_confirmed": True}
                logger.info("[info_extractor] Job resolved unambiguously: %s",
                            candidates[0].get("job_no"))
            elif accumulated_info.get("job_no"):
                # No named-client conflict and a job is already known (active page
                # or explicit job number) — accept it, and adopt the job's own
                # client name so the quotation shows the authoritative value.
                job = job_db.find_by_job_no(accumulated_info["job_no"])
                if job:
                    _apply_job(accumulated_info, job)
                job_flag_updates = {"job_choice_confirmed": True}
            elif not named:
                # Nothing in the request (or the conversation) names a job. With
                # exactly one active job there is nothing to ask — use it.
                only = _sole_active_job()
                if only:
                    _apply_job(accumulated_info, only)
                    job_flag_updates = {"job_choice_confirmed": True}
                    logger.info("[info_extractor] Only one active job — using %s", only.get("job_no"))
            # else: nothing to resolve → normal missing-field clarifier.

    logger.debug("Accumulated info: %s", accumulated_info)

    # STEP 4: Validate completeness — required fields block; optional fields are
    # asked once (skippable) via the optional_asked flag.
    all_missing = validate_required_fields(accumulated_info or {}, required_fields)
    missing_required = [f for f in all_missing if f not in optional_field_names]
    missing_optional = [f for f in all_missing if f in optional_field_names]
    optional_asked = bool(state.get("optional_asked"))
    logger.debug("Missing required: %s | optional: %s | optional_asked: %s",
                 missing_required, missing_optional, optional_asked)

    ask = list(missing_required)
    will_ask_optional = bool(missing_optional) and not optional_asked
    if will_ask_optional:
        ask += missing_optional

    if ask:
        logger.debug("Incomplete - routing back to clarifier node")
        return {
            "human_clarification_flag": True,
            "missing_fields": ask,
            "optional_missing_fields": missing_optional,
            "extracted_info": accumulated_info,
            "optional_asked": optional_asked or will_ask_optional,
            "clarification_override": None,   # a question from an earlier pass must not be reused
            **job_flag_updates,
        }

    # Every new line item needs a unit (quantity may default to 1): ask once,
    # listing the items the user gave no unit for (at most twice, never loop).
    asked = int(state.get("unit_asked") or 0)
    if asked < 2:
        no_unit = _items_missing_unit(state, accumulated_info)
        if no_unit:
            logger.info("[info_extractor] Items without a unit: %s", no_unit)
            return {
                "human_clarification_flag": True,
                "missing_fields": None,
                "extracted_info": accumulated_info,
                "unit_asked": asked + 1,
                "clarification_override": _unit_question(
                    no_unit, language.reply_language(state.get("session_id"), state.get("user_input"))),
                **job_flag_updates,
            }

    logger.debug("Complete - proceeding to planner node")
    return {
        "human_clarification_flag": False,
        "missing_fields": None,
        "clarification_override": None,
        "extracted_info": accumulated_info,
        **job_flag_updates,
    }


# ------------------------------------------------------------ #
#                      Helper Functions                        #
# ------------------------------------------------------------ #

def format_message(msg) -> str:
    if isinstance(msg, dict):
        role = msg.get('type', 'unknown')
        content = msg.get('content', '')
    else:
        role = msg.type if hasattr(msg, 'type') else 'unknown'
        content = msg.content if hasattr(msg, 'content') else ''
    return f"{role}: {content}"

def build_extraction_schema(
    required_fields: list[str],
    user_fields: dict | None = None,
) -> type[BaseModel]:
    field_definitions: dict[str, Any] = {}
    for field_name in required_fields:
        field_type = str | None
        if user_fields and field_name in user_fields:
            prop_type = user_fields[field_name].get("type")
            if prop_type == "array":
                # Typed items from the template (e.g. quotation items: description,
                # quantity, unit, unit_price, discount) so the model must return
                # numbers in the right keys — not free-form {"amount": "一萬七千蚊"}.
                item_model = _array_item_model(field_name, user_fields[field_name])
                field_type = (list[item_model] | None) if item_model else (list | None)
            elif prop_type == "number":
                field_type = float | None
        field_definitions[field_name] = (field_type, Field(default=None))

    ExtractedInfo = create_model(
        'ExtractedInfo',
        **field_definitions
    )

    return ExtractedInfo


_JSON_TYPES = {"number": float, "integer": int, "string": str, "boolean": bool}


def _array_item_model(field_name: str, prop_def: dict) -> type[BaseModel] | None:
    """Pydantic model for one element of a template array field, from its
    `items.properties` (JSON-schema types). None when the template has none."""
    props = (prop_def.get("items") or {}).get("properties") or {}
    fields = {
        key: (_JSON_TYPES.get((spec or {}).get("type"), str) | None, Field(default=None))
        for key, spec in props.items()
    }
    if not fields:
        return None
    if "description" in fields:
        # Line items: the model decides the structure, code formats it
        # (extract_quotation_info_tool numbers sub-points as <item>.1, <item>.2 …).
        fields["description"] = (str | None, Field(
            default=None,
            description="The item's heading / name, in the user's exact words (e.g. 外牆及結構, "
                        "提供檢測結果分析及維修方案) — without the 第X項 marker and WITHOUT the price: an "
                        "amount at the end of the title is the price (天台及平台防水效能六千八 → 天台及平台防水效能).",
        ))
        fields["sub_points"] = (list[str] | None, Field(
            default=None,
            description="When the user numbers the points (第一點, 第二點 …), exactly one entry per numbered point, "
                        "word for word. Otherwise: every detail / task the user said for this item beyond its heading — one short entry "
                        "per distinct task, in order, split at joining words (同 / 同埋 / 及 / 、) without "
                        "keeping them. Never drop a detail; keep the user's exact words, including commas / "
                        "colons inside a point. Empty only when nothing beyond the heading was said.",
        ))
        fields["numbered_points"] = (bool | None, Field(
            default=None,
            description="True when the user numbered this item's points (第一點, 第二點 … / point 1, 2 …), "
                        "even if there is only one.",
        ))
        if "unit" in fields:
            fields["unit"] = (str | None, Field(
                default=None,
                description="The unit of measure the user stated for this item (項, 部, 次, 個, 套, lot …): "
                            "from a count with a measure word (一項 → 項, 兩部 → 部) or from a reply that "
                            "sets units for several / all items (全部都係項). null when no unit was stated — "
                            "never guess or default it; the app asks the user.",
            ))
        if "quantity" in fields:
            fields["quantity"] = (float | None, Field(
                default=None,
                description="How many units (兩部 → 2). null when not said (the app uses 1).",
            ))
    return create_model(f"{field_name.title().replace('_', '')}Item", **fields)


def _build_field_instructions(required_fields: list[str], user_fields: dict | None) -> str:
    """
    Build LLM extraction instructions from the template field dictionary.

    When user_fields is available (schema-driven), uses field type/description
    as structured context. Falls back to hardcoded FIELD_EXTRACTION_INSTRUCTIONS.
    """
    lines = []
    for field in required_fields:
        if user_fields and field in user_fields:
            prop_def = user_fields[field]
            prop_type = prop_def.get("type", "string")
            desc = prop_def.get("description", "")

            if prop_type == "array":
                item_props = dict(prop_def.get("items", {}).get("properties", {}))
                if "description" in item_props:
                    item_props["sub_points"] = {}   # see _array_item_model / rule 2.6c
                    item_props["numbered_points"] = {}
                sub_fields = ", ".join(item_props.keys()) if item_props else ""
                instruction = f"List of items, each with: {sub_fields}" if sub_fields else "List of items"
            elif prop_type == "number":
                instruction = desc or "Numeric value"
            else:
                instruction = desc or f"Extract the value for '{field.replace('_', ' ')}'"

            lines.append(f"- {field} ({prop_type}): {instruction}")
        else:
            lines.append(f"- {field}: {get_field_extraction_instruction(field)}")

    return "\n".join(lines)


def extract_info(user_input: str, messages: list, required_fields: list[str], user_fields: dict | None = None,
                 conversation_history: str | None = None,
                 finance_entities: dict | None = None,
                 request_so_far: str | None = None) -> dict:
    if not required_fields:
        # Workflows with no `needs` (e.g. job:query) have nothing to extract.
        return {}
    field_instructions = _build_field_instructions(required_fields, user_fields)

    # Shared conversation window (memory.window in omni-staged.yaml), so
    # references like "this job" resolve against earlier turns.
    prompt = get_prompt(
        "finance.info_extraction",
        user_input=user_input,
        request_so_far=(request_so_far or "(just the current input)").replace("\n", "\n    "),
        conversation_history=conversation_history or "(No previous messages)",
        finance_entities=format_entities(finance_entities).replace("\n", "\n    "),
        field_instructions=field_instructions
    )

    ExtractionSchema = build_extraction_schema(required_fields, user_fields)
    result = invoke_llm(prompt, ExtractionSchema, llm_model=workflow_model())

    extracted = {k: v for k, v in result.model_dump().items() if v is not None}

    return extracted


def merge_extracted_info(existing: dict, new: dict) -> dict:
    merged = (existing or {}).copy()
    merged.update(new)
    return merged


def validate_required_fields(extracted: dict, required: list[str]) -> list[str]:
    missing = [f for f in required if extracted.get(f) is None]
    return missing


# ------------------------------------------------------------ #
#        Trace a referenced quotation for invoice/receipt      #
# ------------------------------------------------------------ #

def _recent_quotation(session_id) -> str | None:
    """The quotation this conversation most recently created / showed / changed
    (skipping any that no longer exist, e.g. deleted since)."""
    try:
        from util_services import entity_memory
        for q in entity_memory.get(session_id).get("quotations") or []:
            quo_no = q.get("quo_no")
            if quo_no and quotation_db.find_items_by_quo_no(quo_no):
                return quo_no
    except Exception:
        pass
    return None


def _delete_question(quo_no: str, lang: str) -> str:
    row = (quotation_db.find_items_by_quo_no(quo_no) or [{}])[0]
    what = " · ".join(str(v) for v in (row.get("client_name"), row.get("project_name")) if v)
    total = row.get("total_amount")
    money = f"{row.get('currency') or ''} {float(total):,.2f}".strip() if total is not None else ""
    if lang == "english":
        return (f"Delete quotation {quo_no}{f' ({what}' + (f', {money}' if money else '') + ')' if what else ''}? "
                f"This removes it permanently, including its edits and signatures. Reply \"yes\" to delete it, "
                f"or \"no\" to keep it.")
    zh_what = f"（{what}{'，' + money if money else ''}）" if what else ""
    if lang == "simplified_chinese":
        return f"确定要删除报价单 {quo_no}{zh_what}吗？删除后无法复原，包括已作的修改和签名。回复「是」删除，或「否」保留。"
    return f"確定要刪除報價單 {quo_no}{zh_what}嗎？刪除後無法復原，包括已作的修改和簽名。回覆「是」刪除，或「否」保留。"


# Adding items to an existing quotation ("加多兩項。第五項…", "再加…", "add an item").
_ADDING_ITEMS = re.compile(r"(加多|再加|繼續|继续|補充|补充|加一項|加一项|\badd\b)", re.I)
# "第五項" starts an item; "第一點" starts one of its details.
_ITEM_SPLIT = re.compile(r"第([一二三四五六七八九十\d]+)[項项]")
_POINT_SPLIT = re.compile(r"第[一二三四五六七八九十\d]+[點点]")
# A unit is said as a count (or 每) + measure word: 一項, 兩部, 每部, 3 sets.
_UNIT_SAID = re.compile(
    r"(?:[一二兩两三四五六七八九十百千\d]+|每)\s*(項|项|部|次|個|个|套|樓層|楼层|層|层|台|件|座|間|间|批|位|條|条"
    r"|lots?|sets?|units?|pcs?|pieces?)", re.I)


def _cn_to_int(text: str) -> int | None:
    if text.isdigit():
        return int(text)
    digits = "一二三四五六七八九"
    if text == "十":
        return 10
    if text.startswith("十"):
        return 10 + digits.index(text[1]) + 1 if len(text) > 1 else 10
    if len(text) == 1 and text in digits:
        return digits.index(text) + 1
    if len(text) >= 2 and text[1] == "十":
        return (digits.index(text[0]) + 1) * 10 + (digits.index(text[2]) + 1 if len(text) > 2 else 0)
    return None


def _units_said(request: str) -> list[tuple[int, str, str | None]]:
    """(item no, heading, unit or None) for each 第X項 in the user's request —
    the unit only from that item's own words before its first 第X點 (so a
    detail like "兩部電梯" or the "加多兩項" count never counts)."""
    parts = _ITEM_SPLIT.split(request)
    out = []
    for k in range(1, len(parts) - 1, 2):
        no = _cn_to_int(parts[k])
        head = _POINT_SPLIT.split(parts[k + 1])[0]
        heading = re.split(r"[，,。；;]", head.strip("，,。 ：:"))[0].strip()
        found = _UNIT_SAID.search(head)
        out.append((no or len(out) + 1, heading, found.group(1) if found else None))
    return out


class _ItemUnit(BaseModel):
    number: int | None = Field(default=None, description="The item number the user gave (第五項 → 5), or null.")
    heading: str | None = Field(default=None, description="The item's name in the user's words, without 第X項 "
                                "and without its price (天台及平台防水效能六千八 → 天台及平台防水效能).")
    unit: str | None = Field(default=None, description="The unit stated for this item, or null.")


class _ItemUnits(BaseModel):
    items: list[_ItemUnit] = Field(default_factory=list)


# "加多兩項 / 再加一項" counts the items being added; its 項 is not a unit.
_ADD_COUNT = re.compile(r"(加多|再加|多加|加)\s*[一二兩两三四五六七八九十\d]+\s*[項项]")


def _llm_items(transcript: str) -> list[_ItemUnit]:
    """The new line items as the model reads them: number, heading (no price) and unit."""
    text = _ADD_COUNT.sub(lambda m: m.group(1) + "項目", transcript)
    try:
        return invoke_llm(get_prompt("finance.item_units", request=text), _ItemUnits,
                          llm_model=workflow_model()).items
    except Exception:
        logger.warning("[info_extractor] item/unit parsing failed", exc_info=True)
        return []


def _units_from_replies(transcript: str) -> dict[int, str]:
    """Units the user gave in reply to our question ("全部都是項", "第二項係次")."""
    found = _llm_items(transcript)
    return {(i.number or n): i.unit.strip() for n, i in enumerate(found, start=1) if (i.unit or "").strip()}


def _items_missing_unit(state: FinanceAgentState, info: dict) -> list[tuple[int, str]]:
    """(item number, heading) of the new line items whose unit the user hasn't
    given yet. Units the user stated are written onto the extracted items."""
    intents = set(state.get("intents") or [])
    transcript = state.get("request_transcript") or [f"User: {state.get('user_input') or ''}"]
    request = transcript[0][len("User: "):] if transcript[0].startswith("User: ") else transcript[0]
    said = _units_said(request)
    creating = "quotation:create" in intents and isinstance(info.get("items"), list)
    adding = "quotation:update" in intents and bool(said) and bool(_ADDING_ITEMS.search(request))
    if not (creating or adding):
        return []

    replies = _units_from_replies("\n".join(transcript)) if state.get("unit_asked") else {}
    if adding:
        missing = [(no, heading) for no, heading, unit in said if not unit and not replies.get(no)]
        if missing:
            # Headings for the question come from the model: dictated text often runs the
            # price onto the title ("天台及平台防水效能六千八"), which only it can tell apart.
            names = {i.number: i.heading.strip() for i in _llm_items(request) if i.number and (i.heading or "").strip()}
            missing = [(no, names.get(no) or heading) for no, heading in missing]
        return missing

    items = [i for i in info["items"] if isinstance(i, dict)]
    if len(said) != len(items):
        # Items weren't given as 第X項 — trust the extractor (told never to guess).
        return [(n, str(i.get("description") or "").strip())
                for n, i in enumerate(items, start=1) if not str(i.get("unit") or "").strip()]
    missing = []
    for n, (item, (no, _, unit)) in enumerate(zip(items, said), start=1):
        unit = unit or replies.get(no) or replies.get(n)
        item["unit"] = unit or None   # only what the user said — never a guess
        if not unit:
            missing.append((n, str(item.get("description") or "").strip()))
    return missing


_CN_NUM = "零一二三四五六七八九十"


def _cn(n: int) -> str:
    if n <= 10:
        return _CN_NUM[n]
    if n < 20:
        return "十" + (_CN_NUM[n - 10] if n > 10 else "")
    return f"{n}"


def _unit_question(items: list[tuple[int, str]], lang: str) -> str:
    if lang == "english":
        lines = "\n".join(f"- Item {n}: {h}" for n, h in items)
        return (f"What unit should these items use?\n{lines}\n"
                f"(e.g. 項 / lot, 部, 次 — you can reply \"all 項\")")
    lines = "\n".join(f"第{_cn(n)}項　{h}" for n, h in items)
    if lang == "simplified_chinese":
        return f"请问以下项目的单位是什么？\n{lines}\n（例如：项、部、次。可回复「全部都是项」）"
    return f"請問以下項目的單位是什麼？\n{lines}\n（例如：項、部、次。可回覆「全部都是項」）"


def _seed_from_lookup(accumulated_info: dict, found: dict) -> list[dict]:
    """Fill client info + items from a history_look_up result. The quotation is
    the source of truth for identity fields (customer/project) — LLM extraction
    sometimes mis-fills project_name with the company name — while address/phone
    keep any user-provided value. Returns the raw quotation item records."""
    items = found.get("items") or []
    if found.get("client_name"):
        accumulated_info["customer_name"] = found.get("client_name")
    if found.get("project_name"):
        accumulated_info["project_name"] = found.get("project_name")
    if found.get("client_address"):
        accumulated_info.setdefault("customer_address", found.get("client_address"))
    if found.get("client_phone"):
        accumulated_info.setdefault("customer_phone", found.get("client_phone"))
    if not accumulated_info.get("items"):
        accumulated_info["items"] = [to_invoice_item(rec, i) for i, rec in enumerate(items, start=1)]
    logger.info("[info_extractor] Seeded from quotation %s (%d items)", found.get("quo_no"), len(items))
    return items


class _PaymentSaid(BaseModel):
    amount: float | None = Field(default=None, description="Amount received (兩萬 → 20000); null if not said.")
    full_amount: bool = Field(default=False, description="The whole / remaining amount was paid (全數, 付清, in full).")
    method: Literal["cash", "cheque", "transfer"] | None = Field(default=None, description="How it was paid.")
    cheque_number: str | None = Field(default=None, description="Cheque number, if said.")
    bank_name: str | None = Field(default=None, description="Bank, if said.")
    date: str | None = Field(default=None, description="Date received, YYYY-MM-DD, if said.")
    transfer_ref: str | None = Field(default=None, description="Bank-transfer reference, if said.")
    skipped_method: bool = Field(default=False, description="Declined to give the method / bank / cheque details.")


def _payment_said(users_words: str) -> _PaymentSaid:
    """What the user said about the payment (omni-staged.yaml -> finance.receipt_payment)."""
    try:
        return invoke_llm(get_prompt("finance.receipt_payment", request=users_words, today=date.today().isoformat()),
                          _PaymentSaid, llm_model=workflow_model())
    except Exception:
        logger.warning("[info_extractor] payment extraction failed", exc_info=True)
        return _PaymentSaid()


def _paid_on_invoice(inv_no: str) -> tuple[float, list[str]]:
    """(amount already received, receipt numbers) for an invoice."""
    from storage.tinydb_receipt_store import receipt_db
    paid, recs = 0.0, []
    for r in receipt_db.list_all():
        if r.get("inv_ref") == inv_no:
            try:
                paid += float(str(r.get("amount_mop") or 0).replace(",", ""))
            except ValueError:
                pass
            recs.append(r.get("rec_no") or "")
    return round(paid, 2), recs


def _receipt_question(kind: str, lang: str, *, client: str, ref: str, cur: str,
                      total: float | None, balance: float | None, amount: float | None = None,
                      receipts: list[str] | None = None) -> str:
    doc_en = "invoice" if ref.upper().startswith("INV-") else "quotation"
    doc_hant = "發票" if doc_en == "invoice" else "報價單"
    doc_hans = "发票" if doc_en == "invoice" else "报价单"
    money = lambda v: f"{cur} {float(v or 0):,.2f}"
    if kind == "paid":
        recs = "、".join(receipts or [])
        if lang == "english":
            return (f"{doc_en.capitalize()} {ref} ({client}) is already paid in full ({', '.join(receipts or [])}). "
                    f"Which invoice is this payment for?")
        if lang == "simplified_chinese":
            return f"{doc_hans} {ref}（{client}）已全数收款（{recs}）。请问这笔收款是针对哪张发票？"
        return f"{doc_hant} {ref}（{client}）已全數收款（{recs}）。請問這筆收款是針對哪張發票？"
    if kind == "amount":
        if lang == "english":
            owed = f", {money(balance)} still owed" if balance is not None and balance != total else ""
            return (f"{client}'s {doc_en} {ref} is {money(total)}{owed}. How much was received this time, and how "
                    f"was it paid (cash, cheque or bank transfer)? For a cheque, please add the cheque number and "
                    f"bank. Reply \"in full\" for the whole amount owed.")
        owed_hans = f"，尚欠 {money(balance)}" if balance is not None and balance != total else ""
        owed_hant = owed_hans
        if lang == "simplified_chinese":
            return (f"{client} 的{doc_hans} {ref} 合计 {money(total)}{owed_hans}。这次收到多少？用什么方式付款"
                    f"（现金、支票或银行转账）？如是支票，请一并提供支票号码及银行。回复「全数」即收取全部尚欠金额。")
        return (f"{client} 的{doc_hant} {ref} 合計 {money(total)}{owed_hant}。今次收到多少？用甚麼方式付款"
                f"（現金、支票或銀行轉賬）？如是支票，請一併提供支票號碼及銀行。回覆「全數」即收取全部尚欠金額。")
    if kind == "details":
        if lang == "english":
            what = "the cheque number and the paying bank" if amount == "cheque" else "the paying bank"
            return f"Please give {what} for the receipt, or reply \"skip\" to leave it blank."
        if lang == "simplified_chinese":
            what = "支票号码及付款银行" if amount == "cheque" else "付款银行"
            return f"请提供收据上的{what}；如不需要，回复「略过」留空。"
        what = "支票號碼及付款銀行" if amount == "cheque" else "付款銀行"
        return f"請提供收據上的{what}；如不需要，回覆「略過」留空。"
    # kind == "method"
    if lang == "english":
        return (f"Received {money(amount)} for {doc_en} {ref}. How was it paid — cash, cheque or bank transfer? "
                f"For a cheque, please add the cheque number and bank. Reply \"skip\" to leave it blank.")
    if lang == "simplified_chinese":
        return (f"已收 {money(amount)}（{doc_hans} {ref}）。请问用什么方式付款——现金、支票还是银行转账？"
                f"如是支票，请提供支票号码及银行；回复「略过」则留空。")
    return (f"已收 {money(amount)}（{doc_hant} {ref}）。請問用甚麼方式付款——現金、支票還是銀行轉賬？"
            f"如是支票，請提供支票號碼及銀行；回覆「略過」則留空。")


def _seed_receipt(state: FinanceAgentState, accumulated_info: dict, active_context: dict) -> str | None:
    """Receipt path: find what the payment is for (the client's / job's latest invoice,
    else quotation) and fill the receipt from it plus what the user said about the
    payment. Returns a question when something the receipt needs is missing — the
    amount (and how it was paid), or the invoice is already paid in full — else None."""
    transcript = state.get("request_transcript") or [f"User: {state.get('user_input') or ''}"]
    users_words = "\n".join(l[len("User: "):] for l in transcript if l.startswith("User: ")) \
        or (state.get("user_input") or "")
    src = look_up_payment_source(users_words, active_context, accumulated_info.get("received_from"))
    if not src:
        return None   # nothing to pay against — the generic clarifier asks who it's from
    lang = language.reply_language(state.get("session_id"), state.get("user_input"))
    ref = src.get("ref_no") or ""
    client = src.get("received_from") or ""
    cur = src.get("currency") or "MOP"
    total = float(src["amount"]) if src.get("amount") is not None else None
    paid, receipts = _paid_on_invoice(ref) if ref.upper().startswith("INV-") else (0.0, [])
    balance = round(total - paid, 2) if total is not None else None

    accumulated_info["received_from"] = client
    accumulated_info["invoice_number"] = ref
    accumulated_info["project_name"] = src.get("project_name") or ""
    accumulated_info["payment_for"] = src.get("project_name") or ""
    accumulated_info["currency"] = cur

    said = _payment_said(users_words)
    logger.info("[info_extractor] Receipt for %s (total %s, paid %s): said %s", ref, total, paid, said.model_dump())
    if said.amount is None and balance is not None and balance <= 0.005 and receipts:
        return _receipt_question("paid", lang, client=client, ref=ref, cur=cur, total=total, balance=balance,
                                 receipts=receipts)
    amount = said.amount if said.amount else (balance if said.full_amount else None)
    if amount is None:
        return _receipt_question("amount", lang, client=client, ref=ref, cur=cur, total=total, balance=balance)
    # Each question is asked at most once; 「略過」 skips the rest (they stay editable later).
    asked = [l for l in transcript if l.startswith("Assistant")]
    asked_method = any(m in l for l in asked for m in _METHOD_ASKED)
    asked_details = any(m in l for l in asked for m in _DETAILS_ASKED)
    if said.method is None and not said.skipped_method and not asked_method:
        return _receipt_question("method", lang, client=client, ref=ref, cur=cur, total=total, balance=balance,
                                 amount=amount)
    cheque_no = (said.cheque_number or "").strip()
    bank = (said.bank_name or "").strip()
    details_missing = (said.method == "cheque" and not (cheque_no and bank)) or (said.method == "transfer" and not bank)
    if details_missing and not said.skipped_method and not asked_details:
        return _receipt_question("details", lang, client=client, ref=ref, cur=cur, total=total, balance=balance,
                                 amount=said.method)

    accumulated_info["amount_mop"] = f"{float(amount):.2f}"
    accumulated_info["amount_chinese"] = amount_to_chinese(amount, cur)
    accumulated_info["date"] = said.date or date.today().isoformat()
    accumulated_info["payment_method"] = said.method or ""
    accumulated_info["bank_name"] = bank
    # The receipt's 支票/轉賬 line: the cheque number, else how it was paid.
    accumulated_info["check_number"] = (
        cheque_no or {"cheque": "支票", "transfer": "轉賬", "cash": "現金"}.get(said.method or "", "")
        + (f" {said.transfer_ref.strip()}" if said.method == "transfer" and said.transfer_ref else "")
    ).strip()
    return None


# Phrases in our own questions — tell which receipt questions were already asked.
_METHOD_ASKED = ("現金、支票或銀行轉賬", "现金、支票或银行转账", "現金、支票還是銀行轉賬", "现金、支票还是银行转账",
                 "cash, cheque or bank transfer")
_DETAILS_ASKED = ("付款銀行", "付款银行", "paying bank")


def _apply_job(info: dict, job: dict) -> None:
    """Write a resolved job's authoritative fields onto the accumulated info so
    the quotation reflects the job record, not a partial/typed value. Only
    overrides when the job actually has the field (never clobbers with blanks);
    leaves customer_address/phone (user-supplied) untouched."""
    if job.get("job_no"):
        info["job_no"] = job["job_no"]
    if job.get("title"):
        info["project_name"] = job["title"]
    if job.get("client"):
        info["customer_name"] = job["client"]


_CLOSED_JOB_STATUSES = {"COMPLETED", "CANCELLED", "CLOSED", "DELETED"}


def _sole_active_job() -> dict | None:
    """The single job that isn't completed/cancelled, or None if there are 0 or 2+."""
    active = [j for j in job_db.list_all() if (j.get("status") or "").upper() not in _CLOSED_JOB_STATUSES]
    return active[0] if len(active) == 1 else None


def _job_no_in_text(text: str) -> dict | None:
    """The existing job whose number is written in the text ("幫 JCP-26-92-1 開報價單").
    An exact number is unambiguous, so it settles the job before any name search."""
    for job in job_db.list_all():
        no = str(job.get("job_no") or "")
        if no and re.search(rf"(?<![\w-]){re.escape(no)}(?![\w-])", text or "", re.IGNORECASE):
            return job
    return None


def _job_title_in_text(text: str) -> dict | None:
    """The job whose title appears in the text (spaces / case ignored; the
    longest title wins, so "…外牆航拍檢測" beats a shorter title inside it)."""
    hay = "".join((text or "").split()).lower()
    best, best_len = None, 0
    for job in job_db.list_all():
        title = "".join(str(job.get("title") or "").split()).lower()
        if len(title) >= 4 and title in hay and len(title) > best_len:
            best, best_len = job, len(title)
    return best


def _resolve_job_candidates(info: dict) -> list[dict]:
    """Resolve which job(s) a quotation request targets, leaning on wording:
    a named project → fuzzy title match; else fall back to the client name."""
    project = (info.get("project_name") or "").strip()
    client = (info.get("customer_name") or "").strip()
    if project:
        rows = job_db.find_all_by_title(project)
        if rows:
            return rows
    if client:
        return job_db.find_by_client(client)
    return []


def _build_job_choice_question(candidates: list[dict]) -> str:
    """Deterministic 'which project?' question. Lists the candidate jobs by
    project TITLE (not job number, which is meaningless to the user); the items
    are asked in the next step once the project is chosen."""
    client = candidates[0].get("client") or "This client"
    listed = "; ".join(
        f"{i}) {c.get('title')}"
        for i, c in enumerate(candidates, start=1)
    )
    return (
        f"{client} has {len(candidates)} projects: {listed}. "
        "Which project should I create the quotation for? "
        "Reply the number or the project name."
    )


def _parse_job_choice(reply: str, candidates: list[dict]) -> dict | None:
    """Map the user's reply to one candidate job. The reply may combine a choice
    with the line items (e.g. "2 公共部份檢測 8000" or "外牆航拍檢測 4500 mop").
    Order: leading number → explicit job_no → best character overlap with the
    distinctive part of the title (CJK-friendly) → most recent as a last resort."""
    if not candidates:
        return None
    text = (reply or "").strip()
    if not text:
        return candidates[0]

    # 1) Leading number, even when followed by items ("2, 公共部份檢測 8000").
    m = re.match(r"^\s*(\d+)", text)
    if m:
        idx = int(m.group(1))
        if 1 <= idx <= len(candidates):
            return candidates[idx - 1]

    low = text.lower()

    # 2) Explicit job number anywhere in the reply.
    for c in candidates:
        job_no = (c.get("job_no") or "").lower()
        if job_no and job_no in low:
            return c

    # 3) Character-overlap against the distinctive part of each title (the piece
    #    after the shared "客戶-" prefix). Whitespace tokenization doesn't work
    #    for CJK, so score by shared characters and take the clear winner.
    reply_chars = set(low)

    def distinctive(title: str) -> str:
        t = (title or "").strip()
        return (t.rsplit("-", 1)[-1] if "-" in t else t).lower()

    best, best_score = None, 0
    for c in candidates:
        dist = distinctive(c.get("title"))
        score = len(set(dist) & reply_chars) if dist else 0
        if score > best_score:
            best, best_score = c, score
    if best and best_score >= 2:
        return best

    # Unclear → newest (candidates are sorted most-recent-first).
    return candidates[0]


def _build_scope_confirmation(quo_no: str, accumulated_info: dict, raw_items: list[dict], lang: str) -> str:
    """Deterministic invoice-scope question, in the user's language. Single item → a
    simple proceed confirmation; multiple items → one line per item + all-vs-specific ask.
    Items are named by their heading only (sub-points stay in the documents)."""
    client = accumulated_info.get("customer_name") or ""
    # Project name from the quotation itself — accumulated_info's may be an
    # LLM mis-extraction (e.g. the company name).
    project = (raw_items[0].get("project_name") if raw_items else "") or ""
    english = lang == "english"
    simplified = lang == "simplified_chinese"

    def fmt(rec: dict) -> str:
        qty = float(rec.get("quantity") or 1)
        qty_text = str(int(qty)) if qty.is_integer() else f"{qty:g}"
        unit = (rec.get("unit") or "").strip()
        heading = ((rec.get("project_item_description") or "").strip().splitlines() or [""])[0]
        money = f"{rec.get('currency') or ''} {float(rec.get('sub_amount') or 0):,.2f}".strip()
        sep = " " if english or (unit and unit.isascii()) else ""
        return f"{heading} — {qty_text}{sep}{unit}, {money}" if english else f"{heading} — {qty_text}{sep}{unit}，{money}"

    if english:
        who = (client or "the client") + (f" ({project})" if project and project != client else "")
        if len(raw_items) == 1:
            return (f"I found the latest quotation {quo_no} for {who}: {fmt(raw_items[0])}. "
                    f"Would you like me to invoice it?")
        lines = "\n".join(f"{i}. {fmt(rec)}" for i, rec in enumerate(raw_items, start=1))
        return (f"I found the latest quotation {quo_no} for {who}, with {len(raw_items)} items:\n{lines}\n"
                f"Should I invoice all of them, or only some? Reply \"all\", or the item numbers (e.g. 1, 3).")

    who = (client or ("客户" if simplified else "客戶")) + (f"（{project}）" if project and project != client else "")
    if len(raw_items) == 1:
        if simplified:
            return f"我找到{who}最新的报价单 {quo_no}：{fmt(raw_items[0])}。要为这一项开立发票吗？"
        return f"我找到{who}最新的報價單 {quo_no}：{fmt(raw_items[0])}。要為這一項開立發票嗎？"
    lines = "\n".join(f"{i}. {fmt(rec)}" for i, rec in enumerate(raw_items, start=1))
    if simplified:
        return (f"我找到{who}最新的报价单 {quo_no}，共 {len(raw_items)} 项：\n{lines}\n"
                f"要为全部项目开立发票，还是只开其中几项？回复「全部」，或列出项目编号（例如：1、3）。")
    return (f"我找到{who}最新的報價單 {quo_no}，共 {len(raw_items)} 項：\n{lines}\n"
            f"要為全部項目開立發票，還是只開其中幾項？回覆「全部」，或列出項目編號（例如：1、3）。")


class _InvoiceScope(BaseModel):
    scope: Literal["all", "specific"]
    item_numbers: list[int] = Field(default_factory=list, description="1-based item numbers when scope is 'specific'")


def _parse_invoice_scope(reply: str, items: list[dict]) -> list[dict]:
    """Interpret the user's scope reply against the seeded items → filtered items.
    'all'/ambiguous keeps every item; otherwise keeps the numbers they chose."""
    if not items:
        return items
    numbered = "\n".join(f"{i}) {(it.get('description') or '')}" for i, it in enumerate(items, start=1))
    prompt = (
        "The user is choosing which invoice line items to include.\n\n"
        f"Items:\n{numbered}\n\n"
        f'User reply: "{reply}"\n\n'
        'If they want everything (e.g. "all", "everything", "yes", "全部"), set scope="all". '
        'Otherwise scope="specific" and item_numbers = the 1-based numbers they chose. '
        "If unclear, default to scope=\"all\"."
    )
    try:
        out = invoke_llm(prompt, _InvoiceScope, llm_model=workflow_model())
        if out.scope == "all" or not out.item_numbers:
            return items
        picked = [items[n - 1] for n in out.item_numbers if 1 <= n <= len(items)]
        return picked or items
    except Exception as e:
        logger.warning("[info_extractor] scope parse failed, defaulting to all: %s", e)
        return items
