"""quotation:copy — a new job + quotation copied from an earlier quotation.

Users rarely start a quotation from scratch: they take an earlier one (found by
its project and/or client, usually from the last year or two), point it at a
new job — same client or a new one — and change a few things (quantities,
wording, prices). This module holds the pieces info_extractor uses to run that
as a human-in-the-loop flow:

    find source quotation -> read who / which job -> build the draft (full copy
    + the user's changes) -> confirm (further changes loop back) -> handler saves

Nothing here writes to the stores — saving happens in quotation_crud_handler
after the user confirms.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from datetime import date, timedelta
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from finance_agent.services.history_lookup import QUO_NO_RE
from storage.tinydb_job_store import job_db
from storage.tinydb_quotation_store import quotation_db
from util_services import progress
from util_services.reply_reader import read_reply as read_any_reply
from util_services.llm_wrapper import invoke_llm, workflow_model
from util_services.prompt_registry import get_prompt

logger = logging.getLogger(__name__)

# How far back the source quotation is looked for by default ("about 1-2 years").
SEARCH_YEARS = 2
# At most this many candidates are listed for the user to pick from.
MAX_LISTED = 8
# Searches for the source before asking the user: 1 literal (with spelling
# variants) + up to 2 planned ones. Each planned round is one LLM call (~2-4 s).
MAX_SEARCH_ROUNDS = 3

# Document props that belong to the signed original, never to a copy: the
# signature images, signing dates and the status bookkeeping around signing.
_NOT_COPIED_PROPS = ("signature_map", "status_before_signed")


# --------------------------------------------------------------------------- #
#                               Structured outputs                            #
# --------------------------------------------------------------------------- #

class CopyRequest(BaseModel):
    """What the user's words say about the copy (omni-staged.yaml -> finance.quotation_copy_request)."""
    source_quo_no: Optional[str] = Field(default=None, description="Number of the EARLIER quotation to copy, if said.")
    search_terms: List[str] = Field(default_factory=list, description="Each separate word / name the user uses to "
                                    "identify the EARLIER quotation (building, block, place, project, kind of work, "
                                    "client), as said; e.g. ['海濱花園', 'E座', '外牆'].")
    search_from_year: Optional[int] = Field(default=None, description="Earliest year the EARLIER quotation may be "
                                            "from, when the user says when it was (2024, 去年 …).")
    search_to_year: Optional[int] = Field(default=None, description="Latest year the EARLIER quotation may be from.")
    search_older: bool = Field(default=False, description="The user asks to look further back (再舊啲 / older).")
    client_choice: Literal["same", "new", "unknown"] = Field(
        default="unknown", description="Whether the NEW quotation is for the same client as the earlier one.")
    client_said: Optional[str] = Field(default=None, description="The user's exact words saying who the NEW "
                                       "quotation is for (e.g. 同一個客, same client, 俾長聯建築); null if not said.")
    new_client_name: Optional[str] = Field(default=None, description="Client the NEW quotation is for, when different.")
    new_client_address: Optional[str] = Field(default=None, description="That new client's address, if said.")
    new_client_phone: Optional[str] = Field(default=None, description="That new client's phone, if said.")
    skipped_contact: bool = Field(default=False, description="Declined to give the new client's address / phone.")
    new_job_title: Optional[str] = Field(default=None, description="Title of the NEW job, in the user's words.")
    changes: Optional[str] = Field(default=None, description="What to change in the copy, word for word; null if nothing.")


class CopyItem(BaseModel):
    source_no: Optional[int] = Field(default=None, description="This item's number in the earlier quotation "
                                     "(keep it unchanged); null for an item the user added.")
    heading: str = Field(description="The item's heading / name.")
    sub_points: List[str] = Field(default_factory=list, description="The item's detail points, in order, "
                                  "without their 1.1 / 1.2 numbers.")
    quantity: float = Field(default=1, description="How many units.")
    unit: str = Field(default="", description="Unit of measure (項, 部, 次, Lot …).")
    unit_price: float = Field(default=0, description="Price of ONE unit. The item's amount is quantity x unit_price.")


class CopyDraft(BaseModel):
    job_title: str = Field(description="Title of the new job.")
    client_name: str
    client_address: str = ""
    client_phone: str = ""
    currency: str = "MOP"
    remarks: str = Field(default="", description="The quotation's remarks (備註), as written.")
    customer_signer: str = Field(default="", description="Who signs for the client.")
    company_signer: str = Field(default="", description="Who signs for us.")
    items: List[CopyItem] = Field(default_factory=list)


class CopyReply(BaseModel):
    decision: Literal["create", "edit", "cancel"] = Field(
        description="create = approves the draft as shown; edit = asks for any change (even with 'ok'); "
                    "cancel = does not want it.")


# --------------------------------------------------------------------------- #
#                              Finding the source                             #
# --------------------------------------------------------------------------- #

def _norm(text: Any) -> str:
    """Lower-case, no spaces, full-width -> half-width; "Block E" / "Tower E" -> "e座"
    so English and Chinese block names match."""
    t = unicodedata.normalize("NFKC", str(text or "")).lower()
    t = _BLOCK_RE.sub(lambda m: f"{m.group(1)}座", t)
    return "".join(t.split())


_BLOCK_RE = re.compile(r"\b(?:block|blk\.?|tower)\s*([a-z0-9]{1,3})\b")


def _when(row: Dict[str, Any]) -> str:
    """The quotation's date as YYYY-MM-DD (issued date, else when it was saved)."""
    return str(row.get("date_issued") or row.get("date_created") or "")[:10]


def _summaries() -> List[Dict[str, Any]]:
    """One row per quotation, newest first, with its job_no and job title."""
    job_of = {r.get("quo_no"): r.get("job_no") for r in quotation_db.list_all() if r.get("quo_no")}
    titles = {j.get("job_no"): j.get("title") for j in job_db.list_all()}
    rows = quotation_db.distinct_quotations()
    for row in rows:
        row["job_no"] = job_of.get(row["quo_no"])
        row["job_title"] = titles.get(row["job_no"]) or ""
    return rows


def _term_hit(term: str, row: Dict[str, Any]) -> bool:
    """The search term is in the quotation's project name, job title or client
    name — or shares 4+ characters with one ("CCC大樓 quotation" finds "C C C大樓…")."""
    t = _norm(term)
    if not t:
        return False
    for field in (row.get("project_name"), row.get("job_title"), row.get("client_name")):
        f = _norm(field)
        if not f:
            continue
        if t in f or (len(f) >= 4 and f in t):
            return True
        if len(t) >= 4 and any(t[i:i + 4] in f for i in range(len(t) - 3)):
            return True
    return False


def _said_whole_name(row: Dict[str, Any], hay: str) -> bool:
    """The user's words contain the quotation's whole project / client name."""
    return any(len(_norm(f)) >= 4 and _norm(f) in hay
               for f in (row.get("project_name"), row.get("job_title"), row.get("client_name")))


class SourceSearch(BaseModel):
    """Result of looking for the quotation to copy."""
    candidates: List[Dict[str, Any]] = Field(default_factory=list)
    total: int = Field(default=0, description="How many matched before trimming to MAX_LISTED.")
    terms: List[str] = Field(default_factory=list, description="The user's own search terms.")
    searched_as: List[str] = Field(default_factory=list, description="The terms of the search that found the "
                                   "candidates, when the planner changed them (else empty).")
    missed: List[str] = Field(default_factory=list, description="User terms no candidate matches (partial match).")
    window: str = Field(default="", description="The years searched, e.g. 2024–2026; empty = any time.")
    outside_window: bool = Field(default=False, description="Nothing in the window; candidates are from other years.")
    exact: bool = Field(default=True, description="Found with the user's own terms (or their spellings), so a "
                        "single candidate may be used without asking.")


class TermVariants(BaseModel):
    term: str = Field(description="The user's term, as given.")
    variants: List[str] = Field(default_factory=list, description="Other ways the SAME thing may be written.")


class SearchExpansion(BaseModel):
    terms: List[TermVariants] = Field(default_factory=list)


class SearchPlan(BaseModel):
    action: Literal["search", "stop"] = Field(description="search = try another search; stop = nothing sensible "
                                              "left to try, ask the user.")
    terms: List[str] = Field(default_factory=list, description="Terms for the next search; a quotation must "
                             "match all of them (each one against project name, job title or client name).")
    any_time: bool = Field(default=False, description="Search all years instead of the window.")


# Words too generic to search on by themselves: a variant that is only one of
# these would match every quotation.
_GENERIC = {_n for _n in ("大廈", "大厦", "大樓", "大楼", "花園", "花园", "檢測", "检测", "樓宇", "楼宇", "報價", "报价",
                          "報價單", "报价单", "公共部份", "公共部分", "業主", "业主", "管理機關", "管理机关",
                          "building", "inspection", "quotation", "tower", "garden")}


def _usable(variant: str) -> bool:
    n = "".join(str(variant or "").split()).lower()
    return len(n) >= 2 and n not in _GENERIC


def _codes(term: str) -> List[str]:
    """The letter / digit codes in a name ("DD", "FF", "CCC", "E", "2"): a
    spelling variant must keep them — "DD" -> "D座" is another building."""
    text = unicodedata.normalize("NFKC", str(term or "")).lower()
    return [c for c in re.findall(r"[a-z0-9]+", text) if len(c) <= 3 and c not in ("blk",)]


def expand_terms(terms: List[str]) -> List[List[str]]:
    """Each term with the other ways it may be written (translation, simplified /
    traditional, with or without 大廈 / 花園 …) — one cheap LLM call. On failure,
    the terms alone."""
    groups = [[t] for t in terms]
    if not terms:
        return groups
    try:
        out = invoke_llm(get_prompt("finance.quotation_copy_expand", terms=json.dumps(terms, ensure_ascii=False)),
                         SearchExpansion, llm_model=workflow_model())
    except Exception:
        logger.warning("[quotation_copy] term expansion failed", exc_info=True)
        return groups
    by_term = {_norm(tv.term): tv.variants for tv in out.terms}
    for group in groups:
        codes = _codes(group[0])
        extra = [v.strip() for v in by_term.get(_norm(group[0]), [])
                 if v and _usable(v) and all(c in _norm(v) for c in codes)]
        group.extend(v for v in dict.fromkeys(extra) if _norm(v) != _norm(group[0]))
    return groups


def _group_hit(group: List[str], row: Dict[str, Any]) -> bool:
    return any(_term_hit(v, row) for v in group)


def _year_filter(matches: List[Dict[str, Any]], request: CopyRequest, today: date,
                 any_time: bool = False) -> Tuple[List[Dict[str, Any]], str]:
    """The matches inside the years searched, and those years as text."""
    if any_time or request.search_older:          # "再舊啲" after "去年…" means: drop the year limit
        return matches, ""
    if request.search_from_year or request.search_to_year:
        lo = request.search_from_year or request.search_to_year
        hi = request.search_to_year or request.search_from_year
        lo, hi = min(lo, hi), max(lo, hi)
        return ([r for r in matches if lo <= int((_when(r) or "0")[:4] or 0) <= hi],
                f"{lo}" if lo == hi else f"{lo}–{hi}")
    cutoff = (today - timedelta(days=365 * SEARCH_YEARS)).isoformat()
    return [r for r in matches if _when(r) >= cutoff], f"{today.year - SEARCH_YEARS}–{today.year}"


def _run_search(rows: List[Dict[str, Any]], groups: List[List[str]], hay: str, request: CopyRequest,
                today: date, any_time: bool = False) -> SourceSearch:
    """One search: quotations matching the most term groups, inside the window
    (else outside it), newest first."""
    scored = []
    for r in rows:
        hits = sum(_group_hit(g, r) for g in groups)
        score = hits + (1 if _said_whole_name(r, hay) and hits < len(groups) else 0)
        if score:
            scored.append((score, r))
    best = max((s for s, _ in scored), default=0)
    matches = [r for s, r in scored if s == best]       # rows keep newest-first order
    inside, window = _year_filter(matches, request, today, any_time)
    found = inside or matches
    return SourceSearch(candidates=found[:MAX_LISTED], total=len(found), terms=[g[0] for g in groups],
                        missed=[g[0] for g in groups if found and not any(_group_hit(g, r) for r in found)],
                        window=window, outside_window=bool(matches) and not inside and bool(window))


def _vocabulary(rows: List[Dict[str, Any]], limit: int = 150) -> str:
    """The project / job / client names on file, for the planner."""
    names = dict.fromkeys(n.strip() for r in rows
                          for n in (r.get("project_name"), r.get("job_title"), r.get("client_name")) if n and n.strip())
    return "\n".join(list(names)[:limit])


def _describe(search: SourceSearch) -> str:
    if not search.candidates:
        return "0 found"
    sample = "; ".join(f"{c['quo_no']} {_when(c)} {c.get('client_name') or ''} / "
                       f"{c.get('project_name') or c.get('job_title') or ''}" for c in search.candidates[:5])
    missed = f", none also matches {search.missed}" if search.missed else ""
    return f"{search.total} found{missed}: {sample}"


def plan_search(users_words: str, terms: List[str], tried: List[str], vocabulary: str) -> SearchPlan:
    try:
        return invoke_llm(get_prompt("finance.quotation_copy_search_plan", request=users_words,
                                     terms=json.dumps(terms, ensure_ascii=False), tried="\n".join(tried),
                                     names=vocabulary or "(none)"),
                          SearchPlan, llm_model=workflow_model())
    except Exception:
        logger.warning("[quotation_copy] search planning failed", exc_info=True)
        return SearchPlan(action="stop")


def find_source_quotations(
    text: str,
    request: CopyRequest,
    active_quo_no: Optional[str] = None,
    today: Optional[date] = None,
    session_id: Optional[str] = None,
) -> SourceSearch:
    """Quotations the user may mean, best first.

    An explicit quotation number wins. Otherwise (round 1) the user's terms —
    building, block, kind of work, client … — each with the other ways it may be
    written, are matched against every quotation's project name, job title and
    client name; the quotations matching the most terms win, newest first, within
    the years the user said or the last SEARCH_YEARS (older only when nothing is
    found there). When that finds nothing, or only partial matches, a planner
    tries up to MAX_SEARCH_ROUNDS - 1 more searches using the names on file;
    what it finds is always shown to the user to pick (exact=False). With nothing
    said at all, the quotation on the page the user is viewing is used."""
    today = today or date.today()
    rows = _summaries()
    by_no = {r["quo_no"].lower(): r for r in rows}

    for said in filter(None, [request.source_quo_no, *(m.group(0) for m in QUO_NO_RE.finditer(text or ""))]):
        row = by_no.get(said.strip().lower())
        if row:
            return SourceSearch(candidates=[row], total=1, terms=[said])

    terms = list(dict.fromkeys(t.strip() for t in request.search_terms if t and t.strip()))
    if not terms:
        row = by_no.get(str(active_quo_no or "").lower())
        if row:
            return SourceSearch(candidates=[row], total=1)

    hay = _norm(text)
    shown = " + ".join(terms)
    progress.step(session_id, "copy.expand", terms=shown)
    groups = expand_terms(terms)
    progress.step(session_id, "copy.search", terms=shown, round=1, rounds=MAX_SEARCH_ROUNDS)
    result = _run_search(rows, groups, hay, request, today)
    logger.info("[quotation_copy] search round 1 %s -> %s", groups, _describe(result))
    tried = [f"round 1: {groups} -> {_describe(result)}"]

    # Shown, never used without asking: a partial match, one outside the years the user said, or one
    # found only through a spelling variant (the expansion can still propose a different name).
    literal = all(_term_hit(g[0], c) for g in groups for c in result.candidates)
    if result.missed or not literal or (result.outside_window and (request.search_from_year or request.search_to_year)):
        result.exact = False
    settled = bool(result.candidates) and not result.missed
    rounds = 1
    while rounds < MAX_SEARCH_ROUNDS and terms and not settled:
        progress.step(session_id, "copy.plan")
        plan = plan_search(text, terms, tried, _vocabulary(rows))
        plan_terms = list(dict.fromkeys(t.strip() for t in plan.terms if _usable(t)))
        if plan.action != "search" or not plan_terms:
            break
        if any(not any(_term_hit(t, r) for r in rows) for t in plan_terms):
            logger.info("[quotation_copy] planned terms %s are on no quotation — stopping", plan_terms)
            break
        rounds += 1
        progress.step(session_id, "copy.search", terms=" + ".join(plan_terms), round=rounds, rounds=MAX_SEARCH_ROUNDS)
        attempt = _run_search(rows, [[t] for t in plan_terms], hay, request, today, plan.any_time)
        logger.info("[quotation_copy] search round %d %s any_time=%s -> %s",
                    rounds, plan_terms, plan.any_time, _describe(attempt))
        tried.append(f"round {rounds}: {plan_terms} any_time={plan.any_time} -> {_describe(attempt)}")
        full = bool(attempt.candidates) and not attempt.missed
        if attempt.candidates and (not result.candidates or full):
            # The planner's find is always shown for the user to pick, labelled with what was searched.
            result = attempt.model_copy(update={"searched_as": plan_terms, "missed": [], "exact": False})
        settled = full
    return result.model_copy(update={"terms": terms})


def _differs_by(candidates: List[Dict[str, Any]]) -> str:
    """What tells the candidates apart: "project", "client", "year" or ""."""
    def distinct(key) -> int:
        return len({key(c) for c in candidates})
    if distinct(lambda c: _norm(c.get("project_name") or c.get("job_title"))) > 1:
        return "project"
    if distinct(lambda c: _norm(c.get("client_name"))) > 1:
        return "client"
    if distinct(lambda c: _when(c)[:4]) > 1:
        return "year"
    return ""


def parse_source_choice(reply: str, candidates: List[Dict[str, Any]], accepted: bool = False) -> Optional[Dict[str, Any]]:
    """The candidate the user picked: a leading number, a quotation number, or — with one candidate —
    a yes (`accepted`, as the LLM read the reply). None otherwise — the reply is then read as more search clues."""
    text = (reply or "").strip()
    if not text or not candidates:
        return None
    m = re.match(r"^\s*(?:第\s*)?(\d+)\s*(?:張|个|個|号|號)?\s*$", text) or re.match(r"^\s*(?:第\s*)?(\d+)\b", text)
    if m and 1 <= int(m.group(1)) <= len(candidates):
        return candidates[int(m.group(1)) - 1]
    low = text.lower()
    for c in candidates:
        if c.get("quo_no") and c["quo_no"].lower() in low:
            return c
    if len(candidates) == 1 and accepted:    # "是這一張嗎？" -> "係" / "yes"
        return candidates[0]
    return None


# --------------------------------------------------------------------------- #
#                             Reading the request                             #
# --------------------------------------------------------------------------- #

def read_request(users_words: str, source: Optional[Dict[str, Any]] = None) -> CopyRequest:
    """What the user said about the copy, over the whole request so far."""
    about = (f"{source.get('quo_no')} — client {source.get('client_name') or '?'}, "
             f"project {source.get('project_name') or '?'}") if source else "(not found yet)"
    try:
        return invoke_llm(get_prompt("finance.quotation_copy_request", request=users_words, source=about,
                                     today=date.today().isoformat()),
                          CopyRequest, llm_model=workflow_model())
    except Exception:
        logger.warning("[quotation_copy] request reading failed", exc_info=True)
        return CopyRequest()


def said_for_new(value: Optional[str], users_words: str, source_values: List[Any]) -> bool:
    """`value` is something the user said about the NEW job — not a guess, and not
    the earlier quotation's own name repeated: it must be in the user's words, and
    when it equals the source's name it must be said again beyond the reference
    to the source (the model tends to copy the source's project in as the title)."""
    v, hay = _norm(value), _norm(users_words)
    if not v or v not in hay:
        return False
    if any(v == _norm(s) for s in source_values if s):
        return hay.count(v) >= 2
    return True


def resolve_client(request: CopyRequest, source: Dict[str, Any], users_words: str) -> Literal["same", "new", "unknown"]:
    """Same / new client, only from the user's words — never assumed. A named
    client decides it (the source's own name = same, any other = new); "same"
    without a name needs the user's words saying so."""
    name = (request.new_client_name or "").strip()
    if name and said_for_new(name, users_words, [source.get("client_name")]):
        return "same" if _norm(name) == _norm(source.get("client_name")) else "new"
    said = (request.client_said or "").strip()
    if request.client_choice == "same" and said and _norm(said) in _norm(users_words):
        return "same"
    return "unknown"


# --------------------------------------------------------------------------- #
#                                  The draft                                  #
# --------------------------------------------------------------------------- #

_POINT_NO = re.compile(r"^\s*\d+\.\d+\s*")


def _split_description(text: str) -> Tuple[str, List[str]]:
    lines = [ln for ln in str(text or "").splitlines()]
    heading = lines[0].strip() if lines else ""
    points = [_POINT_NO.sub("", ln).strip() for ln in lines[1:] if ln.strip()]
    return heading, points


def build_draft(source_quo_no: str, client: Dict[str, str], job_title: str) -> CopyDraft:
    """A full copy of the source quotation for the new job / client."""
    rows = quotation_db.find_items_by_quo_no(source_quo_no)
    props = quotation_db.get_overrides(source_quo_no)
    first = rows[0] if rows else {}
    items = []
    for no, row in enumerate(rows, start=1):
        heading, points = _split_description(row.get("project_item_description"))
        qty = float(row.get("quantity") or 1)
        sub = float(row.get("sub_amount") or 0)
        items.append(CopyItem(source_no=no, heading=heading, sub_points=points, quantity=qty,
                              unit=row.get("unit") or "", unit_price=(sub / qty) if qty else sub))
    return CopyDraft(
        job_title=job_title,
        client_name=client["name"],
        client_address=client.get("address") or "",
        client_phone=client.get("phone") or "",
        currency=first.get("currency") or "MOP",
        remarks=str(props.get("remarks") or ""),
        customer_signer=str(props.get("customer_signer") or ""),
        company_signer=str(props.get("company_signer") or ""),
        items=items,
    )


def apply_changes(draft: CopyDraft, changes: str) -> CopyDraft:
    """The draft with the user's changes made (anything: quantities, wording,
    prices, items added / removed, remarks, signers). On failure the draft is
    returned unchanged — the confirmation shows the user what will be saved."""
    if not (changes or "").strip():
        return draft
    try:
        edited = invoke_llm(
            get_prompt("finance.quotation_copy_edit",
                       draft=json.dumps(draft.model_dump(), ensure_ascii=False, indent=1),
                       changes=changes.strip()),
            CopyDraft, llm_model=workflow_model())
    except Exception:
        logger.warning("[quotation_copy] applying changes failed", exc_info=True)
        return draft
    known = {i.source_no for i in draft.items if i.source_no}
    for item in edited.items:   # a source_no the draft doesn't have is a new item
        if item.source_no not in known:
            item.source_no = None
    return edited


def read_reply(reply: str) -> str:
    """create / edit / cancel for the user's answer to the confirmation, as the LLM reads it. Creating
    writes a job and a quotation, so the prompt only allows create on a clear approval."""
    try:
        decision = invoke_llm(get_prompt("finance.quotation_copy_reply", reply=reply), CopyReply,
                              llm_model=workflow_model()).decision
    except Exception:
        logger.warning("[quotation_copy] reply reading failed — treating it as changes", exc_info=True)
        return "edit"
    return decision


def item_text(no: int, item: CopyItem) -> str:
    """Stored item text: heading, then its points numbered <no>.1, <no>.2 …"""
    return "\n".join([item.heading.strip()] + [f"{no}.{k} {p.strip()}" for k, p in enumerate(item.sub_points, 1)
                                                if p.strip()])


def amount(item: CopyItem) -> float:
    return round(float(item.quantity) * float(item.unit_price), 2)


def copied_props(source_quo_no: str, draft: CopyDraft) -> Dict[str, Any]:
    """Document props for the copy: the source's (company details, captions …)
    minus its signatures and signing dates, with the draft's remarks / signers."""
    props = {k: v for k, v in quotation_db.get_overrides(source_quo_no).items()
             if k not in _NOT_COPIED_PROPS and not k.endswith("_date")}
    for key in ("remarks", "customer_signer", "company_signer"):
        value = getattr(draft, key)
        if value:
            props[key] = value
        else:
            props.pop(key, None)
    return props


# --------------------------------------------------------------------------- #
#                         Questions and the confirmation                      #
# --------------------------------------------------------------------------- #

def _say(lang: str, en: str, tc: str, sc: str) -> str:
    return en if lang == "english" else sc if lang == "simplified_chinese" else tc


def _money(currency: str, value: float) -> str:
    return f"{currency} {value:,.2f}"


def _qty(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def source_list_question(search: SourceSearch, lang: str) -> str:
    """The candidates, with a narrowing question about what sets them apart."""
    cands = search.candidates
    lines = "\n".join(
        f"{i}. {c.get('project_name') or c.get('job_title') or ''} · {c.get('client_name') or ''} · "
        f"{_when(c)} · {_money(c.get('currency') or '', float(c.get('total_amount') or 0))} · {c['quo_no']}"
        for i, c in enumerate(cands, start=1))
    notes_en, notes_tc, notes_sc = [], [], []
    if search.outside_window:
        notes_en.append(f"none from {search.window}, so these are from other years")
        notes_tc.append(f"{search.window} 年內沒有，以下是其他年份的")
        notes_sc.append(f"{search.window} 年内没有，以下是其他年份的")
    if search.searched_as:
        said, tried = " + ".join(search.terms), " + ".join(search.searched_as)
        notes_en.append(f"nothing matched {said} exactly, so I searched {tried}")
        notes_tc.append(f"沒有完全符合「{said}」的，改為搜尋「{tried}」")
        notes_sc.append(f"没有完全符合「{said}」的，改为搜索「{tried}」")
    if search.missed:
        missed = " / ".join(search.missed)
        notes_en.append(f"none also matches {missed}")
        notes_tc.append(f"沒有一張同時符合「{missed}」")
        notes_sc.append(f"没有一张同时符合「{missed}」")
    note_en = f" ({'; '.join(notes_en)})" if notes_en else ""
    note_tc = f"（{'；'.join(notes_tc)}）" if notes_tc else ""
    note_sc = f"（{'；'.join(notes_sc)}）" if notes_sc else ""
    if search.total > len(cands):
        notes_en.append(f"newest {len(cands)} of {search.total} shown")
        notes_tc.append(f"只列出最新的 {len(cands)} 張，共 {search.total} 張")
        notes_sc.append(f"只列出最新的 {len(cands)} 张，共 {search.total} 张")
    differs = _differs_by(cands) if len(cands) > 1 else "one"
    hint_en = {"project": "Which project / building is it?", "client": "Which client was it for?",
               "year": "Which year was it?", "one": "Is this the one?"}.get(differs, "Which one is it?")
    hint_tc = {"project": "是哪個項目／大廈？", "client": "是哪位客戶的？", "year": "是哪一年的？", "one": "是這一張嗎？"}.get(differs, "是哪一張？")
    hint_sc = {"project": "是哪个项目／大厦？", "client": "是哪位客户的？", "year": "是哪一年的？", "one": "是这一张吗？"}.get(differs, "是哪一张？")
    return _say(
        lang,
        f"I found {len(cands)} earlier quotation{'s' if len(cands) > 1 else ''}{note_en}:\n{lines}\n"
        f"{hint_en} Reply the number, or tell me more (building, block, kind of work, client or year).",
        f"我找到 {len(cands)} 張之前的報價單{note_tc}：\n{lines}\n"
        f"{hint_tc}回覆編號，或提供更多資料（大廈、座數、工程類別、客戶或年份）。",
        f"我找到 {len(cands)} 张之前的报价单{note_sc}：\n{lines}\n"
        f"{hint_sc}回复编号，或者再提供多些资料（大厦、座数、工程类别、客户或年份）。",
    )


def source_not_found_question(lang: str, search: Optional[SourceSearch] = None) -> str:
    """Nothing matched: say what was searched, ask for another detail."""
    terms = " + ".join(search.terms) if search and search.terms else ""
    if not terms:
        return _say(
            lang,
            "Which earlier quotation should I copy? Tell me the building / project, the client, or its number.",
            "要複製哪一張之前的報價單？請告訴我大廈／項目名稱、客戶名稱，或報價單編號。",
            "要复制哪一张之前的报价单？请告诉我大厦／项目名称、客户名称，或报价单编号。",
        )
    return _say(
        lang,
        f"I couldn't find any quotation matching {terms} (I searched project names and client names, any year). "
        "Could you give me another part of the building / project name, the client name, or the quotation number?",
        f"我找不到符合「{terms}」的報價單（已搜尋所有年份的項目名稱及客戶名稱）。"
        "可否提供大廈／項目名稱的其他部分、客戶名稱，或報價單編號？",
        f"我找不到符合「{terms}」的报价单（已搜索所有年份的项目名称及客户名称）。"
        "能否提供大厦／项目名称的其他部分、客户名称，或报价单编号？",
    )


def details_question(source: Dict[str, Any], ask_client: bool, ask_title: bool, ask_contact: bool,
                     new_client: Optional[str], lang: str) -> str:
    """One message asking for whatever is still missing about the new job."""
    src = f"{source['quo_no']}（{source.get('client_name') or ''} · {source.get('project_name') or ''}）"
    src_en = f"{source['quo_no']} ({source.get('client_name') or ''} · {source.get('project_name') or ''})"
    asks_en, asks_tc, asks_sc = [], [], []
    if ask_client:
        old = source.get("client_name") or ""
        asks_en.append(f"Is the new job for the same client ({old}), or a new client? If new, what's its name?")
        asks_tc.append(f"新工作是同一位客戶（{old}），還是新客戶？如果是新客戶，請提供名稱。")
        asks_sc.append(f"新工作是同一位客户（{old}），还是新客户？如果是新客户，请提供名称。")
    if ask_title:
        asks_en.append("What's the title (project name) of the new job?")
        asks_tc.append("新工作的名稱（項目名稱）是甚麼？")
        asks_sc.append("新工作的名称（项目名称）是什么？")
    if ask_contact:
        who = new_client or ""
        asks_en.append(f"Address and phone for {who or 'the new client'}? (optional — reply \"skip\" to leave blank)")
        asks_tc.append(f"{who or '新客戶'}的地址和電話？（可選——回覆「略過」留空）")
        asks_sc.append(f"{who or '新客户'}的地址和电话？（可选——回复「略过」留空）")

    def numbered(asks: List[str]) -> str:
        return asks[0] if len(asks) == 1 else "\n".join(f"{i}. {a}" for i, a in enumerate(asks, start=1))

    return _say(lang,
                f"I'll copy {src_en} onto a new job.\n{numbered(asks_en)}",
                f"我會把 {src} 複製到一個新工作。\n{numbered(asks_tc)}",
                f"我会把 {src} 复制到一个新工作。\n{numbered(asks_sc)}")


def _item_line(no: int, item: CopyItem, currency: str, lang: str) -> str:
    sep = " " if lang == "english" or (item.unit and item.unit.isascii()) else ""
    comma = ", " if lang == "english" else "，"
    return f"{no}. {item.heading} — {_qty(item.quantity)}{sep}{item.unit}{comma}{_money(currency, amount(item))}"


def _item_changes(item: CopyItem, src: CopyItem, currency: str, lang: str) -> List[str]:
    out = []
    if item.heading != src.heading:
        out.append(_say(lang, "heading", "標題", "标题"))
    if [p.strip() for p in item.sub_points] != [p.strip() for p in src.sub_points]:
        out.append(_say(lang, "details", "細項", "细项"))
    if float(item.quantity) != float(src.quantity):
        out.append(_say(lang, "quantity", "數量", "数量") + f" {_qty(src.quantity)}→{_qty(item.quantity)}")
    if item.unit != src.unit:
        out.append(_say(lang, "unit", "單位", "单位") + f" {src.unit or '-'}→{item.unit or '-'}")
    if round(float(item.unit_price), 2) != round(float(src.unit_price), 2):
        out.append(_say(lang, "unit price", "單價", "单价")
                   + f" {_money(currency, src.unit_price)}→{_money(currency, item.unit_price)}")
    return out


def confirmation(source_quo_no: str, original: CopyDraft, draft: CopyDraft, lang: str) -> str:
    """The draft as it will be saved, with what differs from the source marked."""
    by_no = {i.source_no: i for i in original.items}
    mark_new = _say(lang, "  ← new", "  ← 新增", "  ← 新增")
    lines = []
    for no, item in enumerate(draft.items, start=1):
        line = _item_line(no, item, draft.currency, lang)
        src = by_no.get(item.source_no)
        if src is None:
            line += mark_new
        else:
            changed = _item_changes(item, src, draft.currency, lang)
            if changed:
                line += _say(lang, "  ← changed: ", "  ← 已修改：", "  ← 已修改：") + ", ".join(changed)
        lines.append(line)
    kept = {i.source_no for i in draft.items}
    removed = [i for i in original.items if i.source_no not in kept]
    if removed:
        lines.append(_say(lang, "Removed: ", "已刪除：", "已删除：") + "、".join(i.heading for i in removed))

    total = sum(amount(i) for i in draft.items)
    contact = " · ".join(v for v in (draft.client_address, draft.client_phone) if v)
    others = []
    for key, en, tc, sc in (("remarks", "Remarks", "備註", "备注"),
                            ("customer_signer", "Client signer", "客戶簽署", "客户签署"),
                            ("company_signer", "Our signer", "我方簽署", "我方签署")):
        new, old = getattr(draft, key), getattr(original, key)
        if new != old:
            others.append(_say(lang, f"{en} (changed): {new or '-'}", f"{tc}（已修改）：{new or '-'}",
                               f"{sc}（已修改）：{new or '-'}"))
    unchanged_note = _say(lang, "Remarks and signers are copied from the original unless listed above.",
                          "備註及簽署人照原報價單複製（上面列出的除外）。", "备注及签署人照原报价单复制（上面列出的除外）。")
    body = "\n".join(lines + others)
    if lang == "english":
        return (f"Here's the new quotation, copied from {source_quo_no}:\n"
                f"New job: {draft.job_title}\nClient: {draft.client_name}" + (f" ({contact})" if contact else "")
                + f"\n{body}\nTotal: {_money(draft.currency, total)}\n{unchanged_note}\n"
                  "Reply \"OK\" to create the job and quotation, or tell me what else to change.")
    if lang == "simplified_chinese":
        return (f"这是从 {source_quo_no} 复制的新报价单：\n新工作：{draft.job_title}\n客户：{draft.client_name}"
                + (f"（{contact}）" if contact else "") + f"\n{body}\n总额：{_money(draft.currency, total)}\n"
                + f"{unchanged_note}\n回复「确定」建立工作及报价单，或直接说还要修改的地方。")
    return (f"這是從 {source_quo_no} 複製的新報價單：\n新工作：{draft.job_title}\n客戶：{draft.client_name}"
            + (f"（{contact}）" if contact else "") + f"\n{body}\n總額：{_money(draft.currency, total)}\n"
            + f"{unchanged_note}\n回覆「確定」建立工作及報價單，或直接說還要修改的地方。")


# --------------------------------------------------------------------------- #
#                      The flow (one info_extractor pass)                     #
# --------------------------------------------------------------------------- #

def _source_row(quo_no: str) -> Optional[Dict[str, Any]]:
    rows = quotation_db.find_items_by_quo_no(quo_no)
    if not rows:
        return None
    first = rows[0]
    return {"quo_no": quo_no, "client_name": first.get("client_name") or "",
            "client_address": first.get("client_address") or "", "client_phone": first.get("client_phone") or "",
            "project_name": first.get("project_name") or ""}


def copy_step(state: Dict[str, Any]) -> Dict[str, Any]:
    """One info_extractor pass of quotation:copy. Returns the node's state update:
    either a question for the clarifier (human_clarification_flag) or, once the
    user confirms (or cancels), the go-ahead to the handler.

    Stages: pick the source -> ask what's missing about the new job (client,
    title, new client's contact — asked once, skippable) -> show the draft (full
    copy + the user's changes) -> on the reply: create / more changes / cancel."""
    from util_services import language   # local: keeps this module importable without the session layer

    session_id = state.get("session_id")

    reply = state.get("user_input") or ""
    lang = language.reply_language(state.get("session_id"), reply)
    transcript = state.get("request_transcript") or [f"User: {reply}"]
    users_words = "\n".join(line for line in transcript if line.startswith("User:")) or reply
    # The copy creates its own job: a job:create classified alongside would make a second one.
    base = {"intents": [i for i in (state.get("intents") or []) if i != "job:create"], "missing_fields": None}

    def ask(question: str, **flags: Any) -> Dict[str, Any]:
        return {**base, "human_clarification_flag": True, "clarification_override": question, **flags}

    def go(**flags: Any) -> Dict[str, Any]:
        return {**base, "human_clarification_flag": False, "clarification_override": None, **flags}

    # ── "cancel" in reply to any of our questions ends it, nothing created ─────
    asked_before = len(transcript) > 1
    kind = (read_any_reply(state.get("clarification_override") or "Omni asked a question about copying a quotation.",
                           reply) if asked_before else "")
    if kind == "cancel":
        return go(awaiting_copy_confirm=False, awaiting_copy_source=False, copy_confirmed=False, extracted_info={})

    # ── Reply to the confirmation: create it, change more, or cancel ──────────
    if state.get("awaiting_copy_confirm") and state.get("copy_draft") and state.get("copy_source_quo_no"):
        source_quo_no = state["copy_source_quo_no"]
        draft = CopyDraft(**state["copy_draft"])
        decision = read_reply(reply)
        logger.info("[quotation_copy] confirmation reply -> %s", decision)
        if decision == "create":
            return go(awaiting_copy_confirm=False, copy_confirmed=True,
                      extracted_info={"customer_name": draft.client_name, "project_name": draft.job_title,
                                      "source_quotation_no": source_quo_no})
        if decision == "cancel":
            return go(awaiting_copy_confirm=False, copy_confirmed=False, extracted_info={})
        original = build_draft(source_quo_no, {"name": draft.client_name, "address": draft.client_address,
                                               "phone": draft.client_phone}, draft.job_title)
        progress.step(session_id, "copy.edit")
        draft = apply_changes(draft, reply)
        return ask(confirmation(source_quo_no, original, draft, lang),
                   copy_draft=draft.model_dump(), awaiting_copy_confirm=True)

    # ── 1. Which quotation to copy ────────────────────────────────────────────
    flags: Dict[str, Any] = {}
    source_quo_no = state.get("copy_source_quo_no")
    if not source_quo_no:
        candidates = state.get("copy_source_candidates") or []
        picked = parse_source_choice(reply, candidates, kind == "accept") if state.get("awaiting_copy_source") else None
        if picked:
            source_quo_no = picked["quo_no"]
        else:
            # First search, or a reply that adds clues ("外牆嗰張", "2023年", "older"):
            # search again over everything the user has said so far.
            search = find_source_quotations(
                users_words, read_request(users_words), (state.get("active_context") or {}).get("active_quo_no"),
                session_id=session_id)
            n = len(search.candidates)
            progress.step(session_id, "copy.found",
                          found=("No matching quotation found" if not n else
                                 f"Found {search.candidates[0]['quo_no']}" if n == 1 else
                                 f"Found {search.total} matching quotations"))
            logger.info("[quotation_copy] search terms=%s window=%s -> %d found",
                        search.terms, search.window or "any", len(search.candidates))
            if not search.candidates:
                if candidates:   # the extra clue ruled everything out: keep the earlier list
                    return ask(source_list_question(SourceSearch(candidates=candidates, missed=search.terms), lang),
                               awaiting_copy_source=True)
                return ask(source_not_found_question(lang, search))
            if len(search.candidates) > 1 or not search.exact:
                return ask(source_list_question(search, lang),
                           awaiting_copy_source=True, copy_source_candidates=search.candidates)
            source_quo_no = search.candidates[0]["quo_no"]
        flags = {"copy_source_quo_no": source_quo_no, "awaiting_copy_source": False, "copy_source_candidates": None}
        logger.info("[quotation_copy] source quotation: %s", source_quo_no)

    source = _source_row(source_quo_no)
    if not source:   # deleted meanwhile
        return ask(source_not_found_question(lang), copy_source_quo_no=None)

    # ── 2. The new job: client (same / new), title, new client's contact ──────
    request = read_request(users_words, source)
    choice = resolve_client(request, source, users_words)
    source_job = job_db.find_by_job_no(
        (quotation_db.find_items_by_quo_no(source_quo_no) or [{}])[0].get("job_no") or "") or {}
    title = (request.new_job_title or "").strip()
    if not said_for_new(title, users_words, [source["project_name"], source_job.get("title")]):
        title = ""   # never the earlier job's title unless the user says so
    has_contact = bool((request.new_client_address or "").strip() or (request.new_client_phone or "").strip())
    ask_client = choice == "unknown"
    ask_title = not title
    ask_contact = (choice == "new" and not has_contact and not request.skipped_contact
                   and not state.get("copy_contact_asked"))
    if ask_client or ask_title or ask_contact:
        return ask(details_question(source, ask_client, ask_title, ask_contact, request.new_client_name, lang),
                   copy_contact_asked=bool(state.get("copy_contact_asked") or ask_contact), **flags)

    if choice == "same":
        client = {"name": source["client_name"], "address": source["client_address"],
                  "phone": source["client_phone"]}
    else:
        client = {"name": (request.new_client_name or "").strip(),
                  "address": (request.new_client_address or "").strip(),
                  "phone": (request.new_client_phone or "").strip()}

    # ── 3. The draft: everything copied, then the user's changes ──────────────
    progress.step(session_id, "copy.draft", quo_no=source_quo_no)
    original = build_draft(source_quo_no, client, title)
    if (request.changes or "").strip():
        progress.step(session_id, "copy.edit")
    draft = apply_changes(original.model_copy(deep=True), request.changes or "")
    return ask(confirmation(source_quo_no, original, draft, lang),
               copy_draft=draft.model_dump(), awaiting_copy_confirm=True, **flags)
