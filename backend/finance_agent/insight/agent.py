"""Insight Agent (coach): the card's spec -> signals -> an LLM coach -> checks.

Python owns every number, what each number MEANS (readings from the YAML) and the urgency (thresholds —
it decides what the coach leads with; never shown as a verdict). The LLM (prompts.finance.insight /
finance.coach_chat, a business-coach persona) phrases what the numbers mean for the owner and lays out
2–3 paths with their likely effects — it never tells the owner what to do.

Coach chat can plan first (insights.coach_planning: auto plans only when the message names a client or vendor
or asks about history — data the card doesn't hold): finance.coach_plan decides what the owner is asking,
which facts / calculation table / tools the answer needs and the steps; Python runs the tools (read-only:
client_history, vendor_history, report, glossary); finance.coach_chat answers following the plan. The plan,
tool results and any rejected attempts come back as `trace`, so a reply can be debugged.

Every reply is checked in Python (agent.problems): numbers from the facts only, no advice words, no internal
ids, no Cantonese in a written-Chinese chat, the card's own figure not repeated, paths not all starting the
same way, the right language. A failed check is retried once with the reasons; a second failure gives
nothing (the card already answers the question — no insight beats a wrong one).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable, Dict, List, Literal, Optional, Type, TypeVar

from pydantic import BaseModel, Field

from finance_agent.insight.select import lens_for
from finance_agent.insight.signals import (LENSES, Action, Breakdown, Signal, View, client_history, short_name,
                                           vendor_history)
from finance_agent.insight.verify import forbidden_words, numbers, unknown_numbers
from util_services import language
from util_services.llm_wrapper import invoke_llm
from util_services.prompt_registry import get_prompt, insights_config, trace

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 2
T = TypeVar("T", bound=BaseModel)


# ── Output schemas ────────────────────────────────────────────────────────────

class CoachOption(BaseModel):
    text: str = Field(description="ONE sentence: a choice the owner could make and what would likely follow "
                                  "(what it gains, what it costs). Natural wording, never an order.")
    action_id: Optional[str] = Field(default=None, description="The chip id that does exactly this path, or null.")


class InsightDraft(BaseModel):
    read: str = Field(default="", description="ONE sentence to the owner: what this means for their business now.")
    options: List[CoachOption] = Field(default_factory=list, description="2–3 genuinely different paths.")
    ask: str = Field(default="", description="ONE short open question that helps them weigh the paths, or empty.")
    skip: bool = Field(default=False, description="True when nothing adds to the sentence already shown.")


class CoachReply(BaseModel):
    off_topic: bool = Field(default=False, description="Decide FIRST: true when the message is a new request "
                                                       "(quotation, invoice, receipt, recording a payment, an "
                                                       "unrelated report, small talk).")
    answer: str = Field(default="", description="The reply to what the owner just said.")
    breakdown_id: Optional[str] = Field(default=None, description="Calculation table to show under the answer, or null.")
    options: List[CoachOption] = Field(default_factory=list, description="0–3 paths that fit what they said.")
    ask: str = Field(default="", description="At most ONE follow-up question, or empty.")


class ToolCall(BaseModel):
    tool: Literal["client_history", "vendor_history", "report", "glossary"]
    target: Optional[str] = Field(default=None, description="client / vendor name, or glossary term id.")
    metric: Optional[str] = Field(default=None, description="report only: a metric id.")
    period: Optional[str] = Field(default=None, description="report only: a period id.")
    group_by: Optional[str] = Field(default=None, description="report only: a dimension id, or null.")


class CoachPlan(BaseModel):
    new_request: bool = Field(default=False, description="Decide FIRST: a new request for Omni, not about this card.")
    intent: Literal["explain", "weigh_options", "decide", "look_up", "share"] = "weigh_options"
    restated: str = Field(default="", description="The owner's question in one plain English sentence.")
    facts: List[str] = Field(default_factory=list, description="Fact ids the answer needs.")
    breakdown_id: Optional[str] = Field(default=None, description="Calculation table to show, or null.")
    tools: List[ToolCall] = Field(default_factory=list, description="Extra data to fetch (max 3), or empty.")
    steps: List[str] = Field(default_factory=list, description="2–4 short steps for writing the answer.")


# ── Model (one setting; a thread can override it for side-by-side runs) ─────────

_LOCAL = threading.local()


def insight_model() -> str:
    """The coach's model: this thread's override (comparison runs), then INSIGHT_LLM_MODEL, then
    insights.model in the YAML, then the report model."""
    from finance_agent.services.report_engine import report_model
    return (getattr(_LOCAL, "model", None) or os.getenv("INSIGHT_LLM_MODEL")
            or (insights_config() or {}).get("model") or report_model())


@contextlib.contextmanager
def use_model(model: str):
    """Run the coach on `model` in this thread only (the comparison harness runs models side by side)."""
    before = getattr(_LOCAL, "model", None)
    _LOCAL.model = model
    try:
        yield
    finally:
        _LOCAL.model = before


# ── Urgency and readings (Python) ─────────────────────────────────────────────

def tone_of(value: Optional[float], rule: Optional[Dict[str, float]]) -> str:
    """Threshold grammar: {critical: n} / {caution: n} / {positive: n} = value >= n;
    *_below: n = value <= n. Checked critical, caution, positive; nothing matched = neutral."""
    if value is None or not rule:
        return "neutral"
    for tone in ("critical", "caution", "positive"):
        if tone in rule and value >= rule[tone]:
            return tone
        if f"{tone}_below" in rule and value <= rule[f"{tone}_below"]:
            return tone
    return "neutral"


def reading_of(s: Signal, templates: Optional[Dict[str, Any]]) -> Optional[str]:
    """The meaning of a fact from insights.lenses.<lens>.readings: the tone, then pos / neg, then any;
    a list = the first template whose fields are all there."""
    if not templates:
        return None
    sign = "pos" if (s.value or 0) >= 0 else "neg"
    ctx = {"value": s.text, "name": s.name or "", **{k: v for k, v in s.extra.items() if v not in (None, "")}}
    for key in (s.tone, sign, "any"):
        entry = templates.get(key)
        for t in ([entry] if isinstance(entry, str) else list(entry or [])):
            try:
                return t.format(**ctx)
            except (KeyError, IndexError):
                continue
    return None


_UNIT = re.compile(r"[\d.,]+\s*(%|日|days?)$")


def bands_of(s: Signal, rule: Optional[Dict[str, float]]) -> Optional[str]:
    """The thresholds in words, so the coach can answer "is that high?" with the app's rule of thumb.
    Only for % and day figures; money and count triggers are internal."""
    unit = _UNIT.search((s.text or "").strip())
    if not rule or not unit or any(v < 0 for v in rule.values()):   # changes are quoted unsigned; the reading
        return None                                                  # already says up or down and how far
    u = unit.group(1) if unit.group(1) == "%" else " " + unit.group(1)
    parts = []
    for tone in ("critical", "caution", "positive"):
        if tone in rule:
            parts.append(f"{tone} from {rule[tone]:g}{u}")
        if f"{tone}_below" in rule:
            parts.append(f"{tone} at or below {rule[tone + '_below']:g}{u}")
    return "; ".join(parts) or None


def apply_tones(signals: List[Signal], thresholds: Dict[str, Dict[str, float]],
                readings: Optional[Dict[str, Any]] = None) -> None:
    for s in signals:
        s.tone = tone_of(s.value, thresholds.get(s.id))
        s.reading = reading_of(s, (readings or {}).get(s.id))
        s.bands = bands_of(s, thresholds.get(s.id))


def verdict_of(signals: List[Signal]) -> str:
    """Overall urgency: the worst tone; positive only when nothing needs watching. Not shown to the owner."""
    for tone in ("critical", "caution", "positive"):
        if any(s.tone == tone for s in signals):
            return tone
    return "neutral"


# ── What the coach is told ────────────────────────────────────────────────────

@dataclass
class Brief:
    lens: str
    card_spec: Dict[str, Any]
    block: Dict[str, Any]
    view: View
    signals: List[Signal]
    actions: List[Action]
    breakdowns: List[Breakdown]
    urgency: str
    lang: str
    voice: str
    facts: Dict[str, Any]
    names: List[str]

    def facts_text(self, only: Optional[List[str]] = None) -> str:
        if not only:
            return json.dumps(self.facts, ensure_ascii=False, indent=1)
        keep = [f for f in self.facts["signals"] if f["id"] in only]
        rest = [{"id": f["id"], "value": f["value"], "reading": f.get("reading")}
                for f in self.facts["signals"] if f["id"] not in only]
        return json.dumps({"report": self.facts["report"], "signals": keep, "other_signals": rest},
                          ensure_ascii=False, indent=1)

    def breakdowns_text(self, with_rows: bool = False) -> str:
        if not self.breakdowns:
            return "(none)"
        lines = []
        for bd in self.breakdowns:
            lines.append(f"- {bd.id}: {bd.title} — {bd.about}")
            if with_rows:
                lines += [f"    {r['label']} | {r['calc']} | {r['amount']}" for r in bd.rows]
        return "\n".join(lines)

    def actions_text(self) -> str:
        return "\n".join(f"- {a.id} → 「{a.payload['label']}」: {a.about}" for a in self.actions) or "(none)"

    def ids(self) -> List[str]:
        return [s.id for s in self.signals] + [b.id for b in self.breakdowns] + [a.id for a in self.actions]


def _register(lang: str, voice: str) -> str:
    if lang == "english":
        return "english"
    return "cantonese" if voice == "cantonese" and lang == "traditional_chinese" else "written"


def _glossary(terms: List[str]) -> str:
    g = (insights_config() or {}).get("glossary") or {}
    lines = []
    for t in terms:
        e = g.get(t)
        if e:
            lines.append(f"- {t} ({e.get('term', '')}): {e.get('means', '')}"
                         + (f" Usual misreading: {e['misread']}" if e.get("misread") else ""))
    return "\n".join(lines) or "(none)"


def brief(spec: Dict[str, Any], lang: str, today: Optional[date] = None) -> Optional[Brief]:
    """Recompute the card (fresh numbers) and everything the coach may use; None = no lens / nothing to say."""
    from finance_agent.services import report_engine as eng

    cfg = insights_config() or {}
    lens = lens_for(spec or {})
    if not lens:
        return None
    today = today or date.today()
    fields = eng.ReportSpec.model_fields
    result = eng.compute(eng.ReportSpec(**{k: v for k, v in (spec or {}).items() if k in fields}), lang, today)
    block = result.get("block") or {}
    card_spec = block.get("spec") or spec
    view = View(card_spec, block, lang, today, eng)
    out = LENSES[lens](view)
    signals, actions, breakdowns = (out + ([],))[:3] if len(out) == 2 else out
    if not signals:
        return None
    lens_cfg = (cfg.get("lenses") or {}).get(lens) or {}
    apply_tones(signals, lens_cfg.get("thresholds") or {}, lens_cfg.get("readings") or {})
    facts = {"report": {"title": block.get("title"), "period": (block.get("period") or {}).get("label"),
                        "filters": card_spec.get("filters") or {}},
             "signals": [s.fact() for s in signals]}
    names = ([s.name for s in signals if s.name] + [str(v) for s in signals for k, v in s.extra.items()
                                                     if k in ("project", "worst_job") and v])
    return Brief(lens, card_spec, block, view, signals, actions, breakdowns, verdict_of(signals), lang,
                 card_spec.get("voice") or "written", facts, names)


def _base_variables(b: Brief, kind: str) -> Dict[str, str]:
    cfg = insights_config() or {}
    lens_cfg = (cfg.get("lenses") or {}).get(b.lens) or {}
    examples = ((cfg.get("examples") or {}).get(kind) or {}).get(_register(b.lang, b.voice)) or "(none)"
    return {"lens": b.lens, "playbook": (lens_cfg.get("playbook") or "").strip(),
            "glossary": _glossary(lens_cfg.get("glossary") or []), "actions": b.actions_text(),
            "examples": examples.strip(), "voice": b.voice, "language_instruction": language.instruction(b.lang)}


# ── Checks (Python) ───────────────────────────────────────────────────────────

def _per_lang(value: Any) -> List[str]:
    if isinstance(value, dict):
        out: List[str] = []
        for v in value.values():
            out += list(v or [])
        return out
    return list(value or [])


_ID_LIKE = re.compile(r"[A-Za-z]+(?:_[A-Za-z0-9]+)+|(?:collect|pay|client_invoices|vendor_bills|vendor_records|project):(?=\S)")


def problems(b: Brief, texts: List[str], options: List[CoachOption], allowed: str, min_options: int,
             said: str = "", read: str = "") -> List[str]:
    """What is wrong with a reply (empty = it passes)."""
    cfg = insights_config() or {}
    joined = "\n".join([t for t in texts if t] + [o.text for o in options])
    out: List[str] = []
    bad = unknown_numbers(joined, allowed)
    if bad:
        out.append(f"it used numbers that are not in the facts ({', '.join(bad)}) — quote the facts' numbers exactly, "
                   f"or use words")
    words = forbidden_words(joined, _per_lang(cfg.get("never_say")))
    if words:
        out.append(f"it used advice words ({', '.join(words)}) — describe the choice and its likely effect instead")
    leaked = sorted(set(_ID_LIKE.findall(joined)))       # snake_case never belongs in a reply to the owner
    if leaked:
        out.append(f"it wrote internal ids ({', '.join(leaked)}) — use plain words and names")
    if said and read:
        said_money = {v for v, k in _money(said, b.names)}
        repeated = sorted({f"{v:,.0f}" for v, k in _money(read, b.names) if any(abs(v - s) < 1 for s in said_money)})
        if repeated:
            out.append(f"{SOFT[0]} ({', '.join(repeated)}) — say what it means instead")
    if len(options) >= 2:
        heads = [o.text.strip()[:3] for o in options]
        if len(set(heads)) < len(heads):
            out.append(f"{SOFT[1]} — vary how each one begins")
    if len(options) < min_options:
        out.append(f"it gave {len(options)} paths; give 2 or 3 different ones")
    if b.lang in ("traditional_chinese", "simplified_chinese") and b.voice != "cantonese":
        plain = joined
        for n in sorted(set(b.names) | set(cfg.get("cantonese_ok") or []), key=len, reverse=True):
            plain = plain.replace(n, " ")          # names, and written words that contain a mark (關係)
        marks = cfg.get("cantonese_marks") or {}
        found = sorted({c for c in marks if c in plain})
        if found:
            pairs = "、".join(f"{c}→{marks[c]}" if isinstance(marks, dict) and marks.get(c) else c for c in found)
            out.append(f"it used Cantonese words in a written-Chinese chat ({pairs}) — write written Chinese")
    if joined.strip() and not language.matches(joined, b.lang, b.names):
        out.append("it was not written in the required language")
    return out


# Style problems: worth one retry, but a reply with only these is still shown rather than dropped.
SOFT = ("the first sentence repeats the card's figure", "several paths start the same way")
_YEAR = re.compile(r"(?<![\d$])(?:19|20)\d\d(?=\s*年|\s*-|[^\d,.%萬万]|$)")


def _money(text: str, names: List[str]) -> List[Any]:
    """Money-sized figures (≥ 1,000) in a text, leaving out names (濠庭都會-2026年度…) and years."""
    for n in sorted(set(names), key=len, reverse=True):
        text = text.replace(n, " ")
    return [(v, k) for v, k in numbers(_YEAR.sub(" ", text)) if v >= 1000]


def _soft_only(issues: List[str]) -> bool:
    return bool(issues) and all(i.startswith(SOFT) for i in issues)


def _ask(prompt_key: str, variables: Dict[str, str], model: Type[T], check: Callable[[T], List[str]],
         done: Callable[[T], bool], log: List[Dict[str, Any]]) -> Optional[T]:
    """One LLM call, checked; one retry with the reasons; None when it still fails. A last attempt with
    only style problems (SOFT) is kept. Attempts go to `log`."""
    feedback = ""
    for attempt in range(2):
        t0 = time.time()
        try:
            reply = invoke_llm(get_prompt(prompt_key, **variables, feedback=feedback), model, llm_model=insight_model())
        except Exception as e:
            logger.warning("[insight] LLM call failed (%s)", prompt_key, exc_info=True)
            log.append({"step": prompt_key, "error": str(e)[:300], "seconds": round(time.time() - t0, 1)})
            return None
        issues = [] if done(reply) else check(reply)
        keep = not issues or (attempt == 1 and _soft_only(issues))
        log.append({"step": prompt_key, "seconds": round(time.time() - t0, 1), "problems": issues,
                    **({"rejected": reply.model_dump()} if not keep else {}),
                    **({"kept_despite": issues} if keep and issues else {})})
        if keep:
            return reply
        feedback = ("# Your previous answer was rejected\nBecause " + "; and ".join(issues) +
                    ". Write it again, fixing exactly that.")
        logger.info("[insight] retry %d (%s): %s", attempt + 1, prompt_key, "; ".join(issues))
    return None


def _options_out(options: List[CoachOption], actions: List[Action], max_actions: int) -> List[Dict[str, Any]]:
    by_id = {a.id: a for a in actions}
    out, used = [], set()
    for o in options[:3]:
        item: Dict[str, Any] = {"text": o.text.strip()}
        a = by_id.get(o.action_id or "")
        if a and a.id not in used and len(used) < max_actions:
            item["action"] = a.payload
            used.add(a.id)
        out.append(item)
    return out


def as_text(read: str, options: List[Dict[str, Any]], ask: str, table: Optional[Dict[str, Any]] = None) -> str:
    """Plain text of a coach reply: for the conversation memory and for apps that can't draw it."""
    lines = [read.strip()] if read.strip() else []
    if table:
        lines.append(table["title"] + "：" + "；".join(f"{r['label']} {r['amount']}" for r in table["rows"]))
    lines += [f"• {o['text']}" for o in options]
    if ask.strip():
        lines.append(ask.strip())
    return "\n".join(lines)


def _title(lang: str) -> str:
    t = (insights_config() or {}).get("title") or {}
    return t.get(lang) or t.get("english") or "Insight"


# ── Cache: same facts + language + model = same insight ──────────────────────

_MISS = object()
_CACHE: "OrderedDict[str, Optional[Dict[str, Any]]]" = OrderedDict()
_LOCK = threading.Lock()
_CACHE_SIZE = 256


def _cache_get(key: str) -> Any:
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    return _MISS


def _cache_put(key: str, value: Optional[Dict[str, Any]]) -> None:
    with _LOCK:
        _CACHE[key] = value
        _CACHE.move_to_end(key)
        while len(_CACHE) > _CACHE_SIZE:
            _CACHE.popitem(last=False)


# ── The first take under a card ───────────────────────────────────────────────

def generate(spec: Dict[str, Any], lang: str, said: str = "", today: Optional[date] = None,
             log: Optional[List[Dict[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    """The coach's first take on a report card (read + 2–3 paths + a question), or None."""
    b = brief(spec, lang, today)
    if not b:
        return None
    cfg = insights_config() or {}
    variables = {**_base_variables(b, "insight"), "urgency": b.urgency, "facts": b.facts_text(),
                 "said": said.strip() or "(nothing)"}
    key = hashlib.sha1(json.dumps([variables, insight_model()], ensure_ascii=False, sort_keys=True)
                       .encode("utf-8")).hexdigest()
    cached = _cache_get(key)
    if cached is not _MISS:
        return cached
    log = log if log is not None else []
    allowed = b.facts_text() + "\n" + said
    draft = _ask("finance.insight", variables, InsightDraft,
                 check=lambda d: problems(b, [d.read, d.ask], d.options, allowed, 2, said=said, read=d.read),
                 done=lambda d: d.skip, log=log)
    trace("insight", lens=b.lens, urgency=b.urgency, skip=bool(draft and draft.skip), failed=draft is None)
    logger.info("[insight] lens=%s urgency=%s -> %s", b.lens, b.urgency, draft.model_dump_json() if draft else None)
    if draft is None:
        return None                      # not cached: a later try may pass
    if draft.skip or not draft.read.strip():
        _cache_put(key, None)
        return None
    options = _options_out(draft.options, b.actions, int(cfg.get("max_actions", 3)))
    out = {"schema_version": SCHEMA_VERSION, "kind": "insight", "lens": b.lens, "tone": b.urgency,
           "title": _title(lang), "read": draft.read.strip(), "options": options, "ask": draft.ask.strip(),
           "text": as_text(draft.read, options, draft.ask), "spec": b.card_spec}
    _cache_put(key, out)
    return out


# ── Coach chat: plan → tools → answer ─────────────────────────────────────────

_CANTONESE_MSG = re.compile(r"點解|[係嘅咩唔佢啲乜冇咗嚟嗰哋嘢喺]")

TOOLS_HELP = """  client_history(target=client name) — how that client has paid before (usual days after an invoice)
  vendor_history(target=vendor name) — how we have paid that vendor before
  report(metric, period, group_by?) — another figure from the books; metric ∈ {metrics}; period ∈ {periods};
    group_by ∈ {dimensions} or null
  glossary(target=term id) — a plain definition; terms: {terms}"""


def _match(name: str, candidates: List[str]) -> Optional[str]:
    squash = lambda s: re.sub(r"\s+", "", s or "").lower()
    n = squash(name)
    if not n:
        return None
    hits = [c for c in candidates if n in squash(c) or squash(c) in n]
    return min(hits, key=len) if hits else None


def run_tools(b: Brief, calls: List[ToolCall]) -> List[Dict[str, Any]]:
    """Run the plan's tools (read-only, validated); every result is data the answer may quote."""
    from finance_agent.services import report_engine as eng
    cfg = eng._cfg()
    g = (insights_config() or {}).get("glossary") or {}
    out = []
    for c in calls[:3]:
        item: Dict[str, Any] = {"tool": c.tool, "args": c.model_dump(exclude_none=True, exclude={"tool"})}
        try:
            if c.tool == "client_history":
                who = _match(c.target or "", sorted({i.get("client") for i in b.view.facts["invoices"] if i.get("client")}))
                item["result"] = {"client": who, **client_history(b.view, who)} if who else {"error": "no such client"}
            elif c.tool == "vendor_history":
                who = _match(c.target or "", sorted({p.get("vendor") for p in b.view.facts["payables"] if p.get("vendor")}))
                item["result"] = {"vendor": who, **vendor_history(b.view, who)} if who else {"error": "no such vendor"}
            elif c.tool == "glossary":
                item["result"] = g.get(c.target or "") or {"error": "no such term"}
            elif c.tool == "report":
                if c.metric not in cfg.get("metrics", {}) or (c.period and c.period not in cfg.get("periods", [])) \
                        or (c.group_by and c.group_by not in cfg.get("dimensions", [])):
                    item["result"] = {"error": "unknown metric, period or dimension"}
                else:
                    r = eng.compute(eng.ReportSpec(metric=c.metric, period=c.period or "", group_by=c.group_by,
                                                   top_n=5 if c.group_by else None), b.lang, b.view.today)
                    item["result"] = {"label": r["metric_label"], "period": r["period"], "value": r["value_text"],
                                      **({"top": [f"{gr['label']} {gr['text']}" for gr in r["groups"][:5]]}
                                         if r.get("groups") else {})}
        except Exception as e:                      # a tool never breaks the reply
            item["result"] = {"error": str(e)[:200]}
        out.append(item)
    return out


def planning_reason(b: Brief, message: str) -> Optional[str]:
    """Why this message needs the planning step (tools), or None to answer directly. The card's facts already
    answer explain / decide / share questions; a plan pays off when the owner names a client or vendor, or
    asks about history, another period or a comparison (insights.planning_triggers)."""
    trig = (insights_config() or {}).get("planning_triggers") or {}
    text = (message or "").lower()
    if trig.get("names", True) and b.view is not None:
        people = {i.get("client") for i in b.view.facts.get("invoices", [])} | \
                 {p.get("vendor") for p in b.view.facts.get("payables", [])}
        for who in sorted(p for p in people if p):
            if any(len(n) >= 2 and n.lower() in text for n in {who, short_name(who)}):
                return f"names {who}"
    for w in _per_lang(trig.get("words")):
        if str(w).lower() in text:
            return f"asks about history or a comparison ({w})"
    return None


def coach_reply(spec: Dict[str, Any], lang: str, message: str, history: str, today: Optional[date] = None,
                plan: Optional[bool] = None) -> Optional[Dict[str, Any]]:
    """The coach answering the owner about a card. {"handoff": True} = a new request for Omni; None = failed.
    `plan`: True / False forces the planning step; None follows insights.coach_planning (auto | always |
    never). Every result carries `trace` (plan, tool results, attempts, why it planned or not)."""
    from finance_agent.services import report_engine as eng
    cfg = insights_config() or {}
    t: Dict[str, Any] = {"model": insight_model(), "attempts": []}
    b = brief(spec, lang, today)
    if not b:
        return {"handoff": True, "trace": {**t, "planning": False}}
    mode = cfg.get("coach_planning", "auto")
    if plan is not None:
        reason = "forced on" if plan else "forced off"
    elif mode in (True, "always"):
        plan, reason = True, "always"
    elif mode in ("auto", None):
        reason = planning_reason(b, message)
        plan, reason = bool(reason), reason or "no names or history words — answered directly"
    else:
        plan, reason = False, "planning off"
    t.update(planning=plan, planning_reason=reason)
    lens_cfg = (cfg.get("lenses") or {}).get(b.lens) or {}
    if lang == "traditional_chinese":            # the reply follows the register of the owner's latest message
        b.voice = "cantonese" if _CANTONESE_MSG.search(message or "") else "written"
    history = history.strip() or "(none)"
    plan_text = "(no planning step — decide yourself what the owner needs)"
    tool_results: List[Dict[str, Any]] = []
    focus: Optional[List[str]] = None
    if plan:
        rc = eng._cfg()
        variables = {"lens": b.lens, "facts": b.facts_text(), "breakdowns": b.breakdowns_text(),
                     "glossary_terms": ", ".join(lens_cfg.get("glossary") or []),
                     "tools": TOOLS_HELP.format(metrics=", ".join(rc.get("metrics", {})),
                                                periods=", ".join(rc.get("periods", [])),
                                                dimensions=", ".join(rc.get("dimensions", [])),
                                                terms=", ".join((cfg.get("glossary") or {}).keys())),
                     "history": history, "message": message.strip()}
        t0 = time.time()
        try:
            p = invoke_llm(get_prompt("finance.coach_plan", **variables), CoachPlan, llm_model=insight_model())
        except Exception as e:
            t["attempts"].append({"step": "finance.coach_plan", "error": str(e)[:300]})
            p = None
        if p is not None:
            t["plan"] = p.model_dump()
            t["attempts"].append({"step": "finance.coach_plan", "seconds": round(time.time() - t0, 1)})
            if p.new_request:
                return {"handoff": True, "trace": t}
            tool_results = run_tools(b, p.tools)
            t["tools"] = tool_results
            focus = [f for f in p.facts if f in {s.id for s in b.signals}] or None
            plan_text = json.dumps({"intent": p.intent, "restated": p.restated, "steps": p.steps,
                                    "suggested_table": p.breakdown_id, "tool_results": tool_results},
                                   ensure_ascii=False, indent=1)
    facts_text = b.facts_text(focus)
    variables = {**_base_variables(b, "coach"), "facts": facts_text, "breakdowns": b.breakdowns_text(with_rows=True),
                 "plan": plan_text, "history": history, "message": message.strip()}
    allowed = "\n".join([b.facts_text(), b.breakdowns_text(with_rows=True), history, message,
                         json.dumps(tool_results, ensure_ascii=False)])
    reply = _ask("finance.coach_chat", variables, CoachReply,
                 check=lambda r: problems(b, [r.answer, r.ask], r.options, allowed, 0),
                 done=lambda r: r.off_topic, log=t["attempts"])
    logger.info("[coach] lens=%s plan=%s msg=%r -> %s", b.lens, plan, message, reply.model_dump_json() if reply else None)
    if reply is None:
        return {"failed": True, "trace": t}
    if reply.off_topic or not reply.answer.strip():
        return {"handoff": True, "trace": t}
    options = _options_out(reply.options, b.actions, int(cfg.get("max_actions", 3)))
    table = next((bd.payload() for bd in b.breakdowns if bd.id == reply.breakdown_id), None)
    block = {"schema_version": SCHEMA_VERSION, "kind": "coach_reply", "lens": b.lens, "tone": b.urgency,
             "title": _title(lang), "read": reply.answer.strip(), "options": options, "ask": reply.ask.strip(),
             "breakdown": table, "text": as_text(reply.answer, options, reply.ask, table), "spec": b.card_spec}
    return {"answer": reply.answer.strip(), "block": block, "trace": t}
