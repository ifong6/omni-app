"""Cards under a report:query answer — built from the `cards:` section of omni-staged.yaml.

The report engine (report_engine.compute) works out the numbers; this module turns them
into ONE card (metric / breakdown / list), picks the card's `highlight` (the one fact the
reply sentence states), and attaches the actions. Every choice is made here in Python from
the YAML — the LLM never picks a card or a fact.

Payload (schema_version 1), read by the iOS app:
    {type, variant, schema_version, spec, title, period, currency, hero, delta, ratio,
     components, sparkline, chart, note, segments, rows, rows_show, fold, more, footer,
     highlight, actions, period_chips, pinnable, empty}
"""

from __future__ import annotations

import fnmatch
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Optional

from util_services.prompt_registry import cards_config

LANGS = ("english", "traditional_chinese", "simplified_chinese")


# ── Config helpers ────────────────────────────────────────────────────────────

def _cards() -> Dict[str, Any]:
    return cards_config() or {}


def _type_cfg(card_type: str, variant: Optional[str] = None) -> Dict[str, Any]:
    """A card type's settings, with its variant's keys laid over them."""
    base = dict((_cards().get("types") or {}).get(card_type) or {})
    var = (base.get("variants") or {}).get(variant or "") or {}
    return {**base, **var}


def _word(key: str, lang: str, **kw: Any) -> str:
    entry = (_cards().get("labels") or {}).get(key) or {}
    text = entry.get(lang) or entry.get("english") or key
    return text.format(**kw) if kw else text


def _per_lang(value: Any, lang: str) -> str:
    if isinstance(value, dict):
        return value.get(lang) or value.get("english") or ""
    return str(value or "")


def _matches(when: Optional[Dict[str, Any]], spec: Dict[str, Any]) -> bool:
    """`when` against ReportSpec fields: a list = any of; null = not set."""
    for key, want in (when or {}).items():
        have = spec.get(key)
        if want is None:
            if have not in (None, "", False):
                return False
        elif isinstance(want, list):
            if have not in want:
                return False
        elif have != want:
            return False
    return True


def select_card(intent: str, spec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The first `cards.select` rule that matches (card: none -> None)."""
    for rule in _cards().get("select") or []:
        if not fnmatch.fnmatch(intent, rule.get("intent", "")):
            continue
        if rule.get("when") and not _matches(rule["when"], spec):
            continue
        return None if rule.get("card") == "none" else rule
    return None


# ── Number formats ────────────────────────────────────────────────────────────

def plain(value: float, decimals: Optional[int] = None) -> str:
    d = (_cards().get("format") or {}).get("money", {}).get("decimals", 0) if decimals is None else decimals
    return f"{value:,.{d}f}"


def compact(value: float, lang: str) -> str:
    """1,662,140 -> "166.2 萬" (zh) / "1.66M" (en); below `from` the exact figure."""
    c = ((_cards().get("format") or {}).get("money", {}).get("compact") or {}).get(lang)
    if not c or abs(value) < c.get("from", 0):
        return plain(value)
    num = f"{value / c['divisor']:,.{c.get('decimals', 1)}f}".rstrip("0").rstrip(".")
    unit = c.get("unit", "")
    return f"{num}{unit}" if lang == "english" else f"{num} {unit}"


def cash(text_or_value, short: bool = False, lang: str = "english") -> str:
    """A money figure as cards show it: format.money.symbol in front ("$5,700", "-$6,100", "$166.2 萬")."""
    symbol = (_cards().get("format") or {}).get("money", {}).get("symbol", "")
    value = float(text_or_value)
    text = compact(abs(value), lang) if short else plain(abs(value))
    return f"{'-' if value < 0 else ''}{symbol}{text}"


def _say_money(value: float, currency: str) -> str:
    """A money figure inside a reply sentence: "MOP $9,800"."""
    return f"{currency} {cash(value)}"


def _pct(value: float) -> str:
    d = (_cards().get("format") or {}).get("percent", {}).get("decimals", 1)
    return f"{value:.{d}f}".rstrip("0").rstrip(".")


def _short_date(d: Optional[date], lang: str) -> str:
    if not d:
        return "—"
    if lang == "english":
        return d.strftime("%-d %b")
    return f"{d.month}月{d.day}日"


def _range(start: Optional[date], end: Optional[date]) -> str:
    if start is None or end is None:
        return ""
    if start.year == end.year:
        return f"{start.month}/{start.day}–{end.month}/{end.day}"
    return f"{start.isoformat()} – {end.isoformat()}"


# ── Pieces shared by the card types ──────────────────────────────────────────

def _delta(value: float, prev: Optional[float], vs_label: str, good: str) -> Optional[Dict[str, Any]]:
    """Change vs the earlier window, with a tone from the metric's `good` direction."""
    if prev is None:
        return None
    if not prev and (_type_cfg("metric").get("delta") or {}).get("hide_when_previous_is_zero", True):
        return None
    pct = round((value - prev) / abs(prev) * 100, 1) if prev else 0.0
    fmt = (_cards().get("format") or {}).get("delta") or {}
    flat = abs(pct) < fmt.get("flat_under_pct", 1)
    direction = "flat" if flat else "up" if pct > 0 else "down"
    if flat or good == "neutral":
        tone = "neutral"
    else:
        tone = "positive" if (direction == "up") == (good == "up") else "critical"
    return {"pct": pct, "text": f"{abs(pct):.{fmt.get('decimals', 0)}f}%", "direction": direction,
            "vs": vs_label, "tone": tone, "previous": prev}


def _compare_mode(cfg: Dict[str, Any], spec: Any, pid: str) -> str:
    """An asked comparison wins; else the period's automatic one (cards.types.<type>.delta.auto)."""
    if spec.compare != "none":
        return spec.compare
    auto = (cfg.get("delta") or {}).get("auto") or {}
    return auto.get(pid, auto.get("default", "none"))


def _cap(delta: Optional[Dict[str, Any]], prev: float, ctx: Dict[str, Any], label: str = "{amount}",
         row: bool = False) -> Optional[Dict[str, Any]]:
    """From a tiny, zero or negative base a % misleads ("高 3954%"): show the earlier amount, no arrow/tone.
    A row's amount is plain ("去年 $4,200"): MOP appears once on a card, in the hero."""
    cap = ((_cards().get("format") or {}).get("delta") or {}).get("max_pct")
    if delta and (prev <= 0 or (cap and abs(delta["pct"]) > cap)):
        lang = ctx["lang"]
        money = ctx["fmt"] == "money"
        earlier = (cash(prev) if row else cash(prev, short=True, lang=lang)) if money else f"{prev:,.0f}"
        delta.update(basis="amount", tone="neutral", text=label.format(
            amount=f"{ctx['currency']} {earlier}" if money and not row else earlier))
    return delta


def _actions(card_type: str, variant: Optional[str], spec: Dict[str, Any], lang: str,
             fill: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for a in _type_cfg(card_type, variant).get("actions") or []:
        if not _matches(a.get("when"), {**spec, "source": fill.get("source")}):
            continue
        if fill.get("formula") and (a.get("spec") or {}).get("list"):
            continue      # a profit figure has no records of its own to list
        item = {"label": _per_lang(a.get("label"), lang).format(**fill)}
        for key in ("spec", "intent", "mode", "share", "params"):
            if key in a:
                item[key] = a[key]
        if "prefill" in a:
            item["prefill"] = _per_lang(a["prefill"], lang).format(**fill)
        out.append(item)
        if len(out) == 3:
            break
    return out


def _sheet_items(bills: List[Any], buckets: List[Dict[str, Any]], lang: str, eng: Any) -> List[Dict[str, Any]]:
    """One row's records for its sheet: project, number, date, how late, amount — most overdue first."""
    out = []
    for late, i, r in sorted(bills, key=lambda b: -b[0]):
        when = r.get("date_issued") or r.get("date")
        out.append({"title": r.get("project") or r.get("description") or r.get("number") or "—",
                    "sub": " · ".join(x for x in (r.get("number"), _short_date(when, lang) if when else None) if x)
                    or None,
                    "meta": _word("days_overdue", lang, days=late) if late > 0 else _word("not_due", lang),
                    "level": buckets[i].get("level", 0) if buckets else 0,
                    "text": cash(eng._f(r.get("balance")))})
    return out


def _row_actions(metric_id: str, lang: str, row: str, filter_key: str,
                 amounts: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    out = []
    for a in ((_type_cfg("breakdown", "aging").get("row_actions") or {}).get(metric_id) or []):
        item: Dict[str, Any] = {"label": _per_lang(a.get("label"), lang)}
        if "spec" in a:
            spec = dict(a["spec"])
            if "filters" in spec:
                spec["filters"] = {filter_key: row}
            item["spec"] = spec
        for key in ("intent", "mode"):
            if key in a:
                item[key] = a[key]
        if "prefill" in a:
            item["prefill"] = _per_lang(a["prefill"], lang).format(row=row, **(amounts or {}))
        out.append(item)
    return out


def _footer(lang: str, sources: Dict[str, int], tap_spec: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    template = _per_lang(_cards().get("footer"), lang)
    parts = [_word(f"{k}_n", lang, n=n) for k, n in sources.items() if n]
    if not template or not parts:
        return None
    sep = ", " if lang == "english" else "、"
    text = template.format(as_of=datetime.now().strftime("%m/%d %H:%M"), sources=sep.join(parts))
    return {"text": text, **({"spec": tap_spec} if tap_spec else {})}


def _base(card_type: str, variant: Optional[str], ctx: Dict[str, Any]) -> Dict[str, Any]:
    spec = ctx["spec_dict"]
    return {
        "type": card_type, "variant": variant, "schema_version": _cards().get("schema_version", 1),
        "spec": spec, "title": ctx["title"],
        "period": {"id": ctx["pid"], "label": ctx["period_text"], "range": _range(ctx["start"], ctx["end"]),
                   "start": ctx["start"].isoformat() if ctx["start"] else None,
                   "end": ctx["end"].isoformat() if ctx["end"] else None},
        "currency": ctx["currency"] if ctx["fmt"] == "money" else None,
        "pinnable": card_type in (_cards().get("pinnable") or []),
    }


def _num(value: float, ctx: Dict[str, Any]) -> str:
    return cash(value) if ctx["fmt"] == "money" else f"{value:,.0f}"


def _hero(value: float, ctx: Dict[str, Any], sub: Optional[str] = None) -> Dict[str, Any]:
    lang = ctx["lang"]
    text = cash(value, short=True, lang=lang) if ctx["fmt"] == "money" else f"{value:,.0f}"
    exact = _num(value, ctx)
    return {"value": value, "text": text, "exact": exact if exact != text else None, "sub": sub}


def _period_chips(cfg: Dict[str, Any], ctx: Dict[str, Any], eng: Any) -> List[Dict[str, Any]]:
    """The card's period menu (今個月 / 今季 / 今年 / 去年): tap = the same card for that period."""
    return [{"id": p, "label": eng._label("periods", p, ctx["lang"]), "selected": p == ctx["pid"],
             "spec": {"period": p, "start": None, "end": None}}
            for p in cfg.get("period_chip") or []]


def _period_words(ctx: Dict[str, Any]) -> str:
    """How the sentence names the period: its label (今年), or for a custom window its range (1/1–12/15)."""
    if ctx["pid"] == "custom":
        return f"{_range(ctx['start'], ctx['end'])} "
    return ctx["period_text"]


# ── metric ────────────────────────────────────────────────────────────────────

def metric_card(variant: Optional[str], ctx: Dict[str, Any], eng: Any) -> Dict[str, Any]:
    cfg = _type_cfg("metric", variant)
    lang, spec, value = ctx["lang"], ctx["spec"], ctx["value"]
    card = _base("metric", variant, ctx)
    card["title"] = cfg.get("title", "{metric_label}").format(metric_label=ctx["title"])
    card["hero"] = _hero(value, ctx)

    # Change: an asked comparison wins; else the period's automatic one, cut to the same days.
    mode = _compare_mode(cfg, spec, ctx["pid"])
    if mode and mode != "none" and ctx["start"] is not None:
        ps, pe = eng._previous(ctx["start"], ctx["end"], mode)
        prev = eng._value(eng._metric_rows(ctx["facts"], spec, spec.metric, ps, pe)[1], ctx["metric"])
        card["delta"] = _cap(_delta(value, prev, _word(mode, lang), ctx["good"]), prev, ctx)

    formula = ctx["metric_cfg"].get("formula")
    if formula and cfg.get("components"):
        comps = []
        for part_id in formula:
            m, rows = eng._metric_rows(ctx["facts"], spec, part_id, ctx["start"], ctx["end"])
            v = eng._value(rows, m)
            comps.append({"metric": part_id, "label": eng._label("metrics", part_id, lang), "value": v,
                          "text": cash(v), "role": "in" if part_id == formula[0] else "out"})
        comps.append({"metric": spec.metric, "label": ctx["title"], "value": value, "text": cash(value),
                      "role": "result", "tone": "critical" if value < 0 else "positive"})
        card["components"] = comps
        ratio = ctx["metric_cfg"].get("ratio")
        if ratio and cfg.get("ratio"):
            base = next((c["value"] for c in comps if c["metric"] == ratio.get("of")), 0)
            if base:
                card["ratio"] = {"label": _word(ratio.get("label", "margin"), lang),
                                 "pct": round(value / base * 100, 1), "text": f"{_pct(value / base * 100)}%"}

    if variant == "trend":
        card["chart"] = {"kind": "line" if len(ctx["groups"]) > cfg.get("line_over_points", 12) else "bar",
                         "points": [{"label": g["label"], "value": g["value"], "text": _num(g["value"], ctx)}
                                    for g in ctx["groups"]]}
    else:
        spark = cfg.get("sparkline") or {}
        if spark and ctx["start"] is not None:
            months = eng._groups(ctx["rows"], spec.model_copy(update={"group_by": spark.get("group_by", "month"),
                                                                      "top_n": None}),
                                 ctx["metric"], ctx["start"], ctx["end"], lang)
            if len(months) >= spark.get("min_points", 3):
                card["sparkline"] = [{"label": g["label"], "value": g["value"], "text": _num(g["value"], ctx)}
                                     for g in months]
    if cfg.get("note"):
        note = eng._label("notes", spec.metric, lang)
        if note != spec.metric:
            card["note"] = note.format(payment_term_days=eng._term())

    card["period_chips"] = _period_chips(cfg, ctx, eng)
    card["actions"] = _actions("metric", variant, ctx["spec_dict"], lang, {"n": ctx["count"], "formula": bool(formula), "source": ctx["source"]})
    card["footer"] = _footer(lang, ctx["sources"], None if formula else {"list": True, "group_by": None})

    # The one fact worth saying.
    hl: Dict[str, Any] = {"rule": "none", "hero": f"{ctx['currency']} {card['hero']['text']}" if ctx["fmt"] == "money"
                          else card["hero"]["text"], "period": _period_words(ctx), "title": card["title"]}
    for rule in cfg.get("highlight") or []:
        if "delta_over_pct" in rule and card.get("delta") and abs(card["delta"]["pct"]) > rule["delta_over_pct"]:
            hl = {**hl, "rule": "delta_over_pct", "pct": card["delta"]["pct"], "direction": card["delta"]["direction"],
                  "vs": card["delta"]["vs"]}
            if card["delta"].get("basis") == "amount":   # too big a jump for a %: say both amounts
                hl.update(rule="delta_from_small", previous=card["delta"]["text"])
            break
        if "top_contributor" in rule and ctx["rows"] and value > 0:
            dim = rule["top_contributor"]
            tops = eng._groups(ctx["rows"], spec.model_copy(update={"group_by": dim, "top_n": None}),
                               ctx["metric"], ctx["start"], ctx["end"], lang)
            if tops and tops[0]["share"] > rule.get("share_over_pct", 0):
                hl = {**hl, "rule": "top_contributor", "name": tops[0]["label"].split(" · ")[0],
                      "share_pct": tops[0]["share"]}
                break
    card["highlight"] = hl
    return card


def _mini_bar(person: Dict[str, Any], card_total: float, cfg: Dict[str, Any]) -> Optional[float]:
    """Aging row bar. split_only: only when the balance spans 2+ age groups, drawn full width as that row's
    own split; otherwise no bar (one group's lateness is already in the text)."""
    mode = (cfg.get("rows") or {}).get("mini_bar", True)
    if mode == "split_only":
        return 1.0 if sum(1 for a in person["ages"] if a > 0) >= 2 else None
    if not mode:
        return None
    return round(person["total"] / card_total, 4) if card_total else 0.0


# ── breakdown ─────────────────────────────────────────────────────────────────

def breakdown_card(variant: Optional[str], ctx: Dict[str, Any], eng: Any) -> Dict[str, Any]:
    if variant == "aging":
        return aging_card(ctx, eng)
    cfg = _type_cfg("breakdown")
    lang, spec = ctx["lang"], ctx["spec"]
    card = _base("breakdown", None, ctx)
    dim_label = eng._label("dimensions", spec.group_by, lang)
    card["title"] = cfg.get("title", "{metric_label}").format(metric_label=ctx["title"], dimension_label=dim_label)
    groups = ctx["all_groups"]
    total = sum(g["value"] for g in groups) or 0.0
    shown_groups = groups[: spec.top_n] if spec.top_n else groups
    shown_total = sum(g["value"] for g in shown_groups)
    sub = None
    if spec.top_n and len(shown_groups) < len(groups) and total:
        sub = f"{eng._TOP.get(lang, eng._TOP['english']).format(n=len(shown_groups))} · " \
              f"{_word('share', lang, pct=_pct(shown_total / total * 100))}"
    card["hero"] = _hero(shown_total, ctx, sub)
    if not (cfg.get("hero") or {}).get("exact", True):
        card["hero"]["exact"] = None     # the rows are exact; the hero only needs the size (16.6 萬)
    whole = len(shown_groups) == len(groups)      # the hero is the whole total (not a top N)

    # Compared with the same days a year earlier (cards.types.breakdown.delta): the total and every row,
    # for dimensions that recur from year to year (a client, a vendor — not a job).
    dcfg = cfg.get("delta") or {}
    mode = _compare_mode(cfg, spec, ctx["pid"]) if spec.group_by in (dcfg.get("dims") or []) else "none"
    prev_by: Optional[Dict[str, float]] = None
    when = ""
    if mode != "none" and ctx["start"] is not None:
        ps, pe = eng._previous(ctx["start"], ctx["end"], mode)
        prev_rows = eng._metric_rows(ctx["facts"], spec, spec.metric, ps, pe)[1]
        prev_by = {g["label"]: g["value"] for g in eng._groups(prev_rows, spec.model_copy(update={"top_n": None}),
                                                                ctx["metric"], ps, pe, lang)}
        when = _word(f"when_{mode}", lang)
        if whole:
            prev_total = sum(prev_by.values())
            card["delta"] = _cap(_delta(total, prev_total, _word(mode, lang), ctx["good"]), prev_total, ctx)
    # What the total is a share of (paid to vendors -> 佔收入 8.9%), same filters and period.
    of = (cfg.get("context_ratio") or {}).get(spec.metric)
    if of and whole and total:
        plain = spec.model_copy(update={"group_by": None, "top_n": None})
        m, base_rows = eng._metric_rows(ctx["facts"], plain, of["of"], ctx["start"], ctx["end"])
        base = eng._value(base_rows, m)
        if base > 0:
            card["ratio"] = {"label": _word(of.get("label", "share_of"), lang), "pct": round(total / base * 100, 1),
                             "text": f"{_pct(total / base * 100)}%"}
    # Each row's records (its sheet) and the jobs behind it (「10 個工程」, when money and a row spans jobs).
    formula = bool(ctx["metric_cfg"].get("formula"))
    records: Dict[str, List[Dict[str, Any]]] = {}
    jobs: Dict[str, set] = {}
    for r in ctx["rows"]:
        key = eng._bucket(r, spec.group_by, ctx["metric"], lang)
        records.setdefault(key, []).append(r)
        if ctx["fmt"] == "money" and spec.group_by != "job" and r.get("job_no"):
            jobs.setdefault(key, set()).add(r["job_no"])
    sheets = not formula and (cfg.get("rows") or {}).get("tap") == "sheet"

    rows = []
    for g in shown_groups:
        name, _, ref = g["label"].partition(" · ")
        share = g["value"] / total * 100 if total else 0.0
        # No bar and no 佔 X% on a row: both repeat the amount, and the rows are already in order.
        row = {"key": g["label"], "title": name, "sub": ref or None, "value": g["value"], "text": _num(g["value"], ctx),
               "share": round(share, 1)}
        n_jobs = len(jobs.get(g["label"], ()))
        if n_jobs:
            row["note"] = _word("jobs_1" if n_jobs == 1 else "jobs_n", lang, n=n_jobs)
        if sheets:
            row["items"] = _row_records(records.get(g["label"], []), ctx, eng)
        if prev_by is not None:
            prev = prev_by.get(g["label"], 0.0)
            if prev > 0:
                row["delta"] = _cap(_delta(g["value"], prev, when, ctx["good"]), prev, ctx,
                                    _word("earlier_amount", lang, when=when, amount="{amount}"), row=True)
                row["change"] = g["value"] - prev
            else:
                row["delta"] = {"basis": "new", "text": _word("earlier_none", lang, when=when), "tone": "neutral"}
                row["change"] = g["value"]       # new this year: all of it is a rise (can be the biggest one)
        rows.append(row)
    all_rows = list(rows)        # the highlight looks at every row, also those folded into 「其他」
    if sheets:
        card["row_tap"] = "sheet"
    card["period_chips"] = _period_chips(cfg, ctx, eng)
    card["actions"] = _actions("breakdown", None, ctx["spec_dict"], lang,
                               {"n": ctx["record_count"], "formula": formula, "source": ctx["source"]})
    # The footer (「來自 41 筆供應商付款 ›」) is the way to every record; a row opens just its own.
    card["footer"] = _footer(lang, ctx["sources"], None if formula else {"list": True, "group_by": None})
    hero = f"{ctx['currency']} {card['hero']['text']}" if ctx["fmt"] == "money" else card["hero"]["text"]
    name = ctx["title"]
    if spec.top_n and len(shown_groups) < len(groups):      # "前 5 名工程理論毛利潤", never the whole year's name
        top = eng._TOP.get(lang, eng._TOP["english"]).format(n=len(shown_groups))
        name = f"{top} {dim_label} {name}" if lang == "english" else f"{top}{dim_label}{name}"
    hl: Dict[str, Any] = {"rule": "none", "hero": hero, "period": _period_words(ctx), "title": name}
    for rule in cfg.get("highlight") or []:
        if "mover_over_pct_of_total" in rule and prev_by is not None and total:
            # The row that moved most in the direction worth watching: a cost's biggest rise, an income's biggest drop.
            watch_up = ctx["good"] != "up"
            moved = [r for r in all_rows if r.get("change") and (r["change"] > 0) == watch_up]
            top = max(moved, key=lambda r: abs(r["change"]), default=None)
            if top and abs(top["change"]) / total * 100 >= rule["mover_over_pct_of_total"]:
                change = top["change"]
                sign = "+" if change > 0 else "-"
                d = card.get("delta") or {}
                hl = {**hl, "rule": "mover", "name": top["title"], "mover_up": change > 0,
                      "change": f"{sign}{cash(abs(change))}" if ctx["fmt"] == "money" else f"{sign}{abs(change):,.0f}"}
                if d.get("direction") in ("up", "down") and not d.get("basis"):
                    hl.update(pct=d["pct"], direction=d["direction"], vs=d["vs"])
                break
        if "leader_share_over_pct" in rule and len(rows) >= rule.get("min_rows", 1) \
                and rows[0]["share"] > rule["leader_share_over_pct"]:
            hl = {**hl, "rule": "leader_share", "name": rows[0]["title"], "share_pct": rows[0]["share"]}
            break
    card["highlight"] = hl
    for r in all_rows:
        r.pop("change", None)    # only for the highlight

    # Top rows, the rest folded into 「其他 N 個」 (opens in place) — never the row the sentence names.
    rcfg = cfg.get("rows") or {}
    show, fold_over = rcfg.get("show", 5), rcfg.get("fold_rest_over", 6)
    if len(rows) > fold_over:
        named = hl.get("name")
        rest = [r for i, r in enumerate(rows) if i >= show and r["title"] != named]
        for r in rest:
            r["folded"] = True
        card["fold"] = {"label": _word("others", lang, n=len(rest)), "text": _num(sum(r["value"] for r in rest), ctx),
                        "count": len(rest)}
    card["rows"] = rows
    return card


def _row_records(recs: List[Dict[str, Any]], ctx: Dict[str, Any], eng: Any) -> List[Dict[str, Any]]:
    """A breakdown row's own records for its sheet, newest first: project, date · method, amount."""
    metric, lang = ctx["metric"], ctx["lang"]
    labels = _cards().get("labels") or {}
    by_job = ctx["spec"].group_by == "job"     # the row is the job: name each record by its number instead
    limit = (eng._cfg().get("limits") or {}).get("max_rows", 50)
    out = []
    for r in sorted(recs, key=lambda r: r.get(metric["date"]) or date.min, reverse=True)[:limit]:
        method = str(r.get("method") or "").lower()
        when = r.get(metric["date"])
        sub = [_short_date(when, lang) if when else None,
               _word(f"method_{method}", lang) if f"method_{method}" in labels else None]
        title = (r.get("description") or r.get("number")) if by_job else (r.get("project") or r.get("description"))
        value = eng._f(r.get(metric.get("value"))) if metric.get("agg", "count") != "count" else None
        out.append({"title": title or r.get("number") or "—", "sub": " · ".join(x for x in sub if x) or None,
                    "text": _num(value, ctx) if value is not None else None})
    return out


def aging_card(ctx: Dict[str, Any], eng: Any) -> Dict[str, Any]:
    cfg = _type_cfg("breakdown", "aging")
    lang, today = ctx["lang"], ctx["today"]
    vendor = ctx["source"] == "payables"
    who = "vendor" if vendor else "client"
    card = _base("breakdown", "aging", ctx)
    card["title"] = cfg.get("title", "{metric_label}").format(metric_label=ctx["title"], dimension_label="")
    buckets = cfg.get("buckets") or []

    def bucket_of(days: int) -> int:
        for i, b in enumerate(buckets):
            if b.get("max_days_overdue") is None or days <= b["max_days_overdue"]:
                return i
        return len(buckets) - 1

    totals = [0.0] * len(buckets)
    people: Dict[str, Dict[str, Any]] = {}
    for r in ctx["rows"]:
        late = eng._days_late(r, today)
        i = bucket_of(late)
        bal = eng._f(r.get("balance"))
        totals[i] += bal
        p = people.setdefault(r.get(who) or "—", {"total": 0.0, "count": 0, "late": 0, "overdue": 0.0,
                                                   "dollar_days": 0.0, "ages": [0.0] * len(buckets), "bills": []})
        p["bills"].append((late, i, r))
        p["total"] += bal
        p["count"] += 1
        p["ages"][i] += bal
        p["dollar_days"] += bal * late
        if late > 0:
            p["late"] = max(p["late"], late)
            p["overdue"] += bal
    value = ctx["value"]
    overdue = sum(t for t, b in zip(totals, buckets) if b.get("level", 0) > 0)
    late_people = sum(1 for p in people.values() if p["late"])
    cur = ctx["currency"]
    sub = (_word("overdue_total_vendors" if vendor else "overdue_total", lang,
                 amount=_say_money(overdue, cur), n=late_people) if overdue else _per_lang(cfg.get("empty"), lang))
    card["hero"] = _hero(value, ctx, sub)
    card["hero"]["tone"] = "critical" if overdue else "positive"
    card["segments"] = [{"id": b["id"], "label": _word(b["id"], lang), "value": round(t, 2), "text": cash(t),
                         "level": b.get("level", 0), "share": round(t / value * 100, 1) if value else 0.0}
                        for b, t in zip(buckets, totals)]
    ranked = sorted(people.items(), key=lambda kv: (-kv[1]["dollar_days"], -kv[1]["total"]))
    rows = []
    for name, p in ranked:
        meta = (_word("oldest_overdue" if p["count"] > 1 else "days_overdue", lang, days=p["late"]) if p["late"]
                else _word("not_due", lang))
        rows.append({"key": name, "title": name, "sub": _word("count", lang, n=p["count"]), "value": round(p["total"], 2),
                     "text": cash(p["total"]), "meta": meta, "meta_tone": "critical" if p["late"] > 60 else
                     "caution" if p["late"] else "neutral",
                     "bar": _mini_bar(p, value, cfg),
                     "levels": [round(a, 2) for a in p["ages"]],
                     "spec": {"list": True, "group_by": None, "filters": {who: name}},
                     "items": _sheet_items(p["bills"], buckets, lang, eng),
                     "actions": _row_actions(ctx["spec"].metric, lang, name, who,
                                             {"overdue": plain(p["overdue"]), "balance": plain(p["total"])})})
    rcfg = cfg.get("rows") or {}
    show, fold_over = rcfg.get("show", 8), rcfg.get("fold_rest_over", 12)
    if len(rows) > fold_over:
        rest = rows[show:]
        card["fold"] = {"label": _word("others", lang, n=len(rest)), "text": cash(sum(r["value"] for r in rest)),
                        "count": len(rest)}
        rows = rows[:show]
    card["rows"] = rows
    note = eng._label("notes", ctx["spec"].metric, lang)
    if note != ctx["spec"].metric:
        card["note"] = note.format(payment_term_days=eng._term())
    card["actions"] = _actions("breakdown", "aging", ctx["spec_dict"], lang, {"n": len(ctx["rows"]), "source": ctx["source"]})
    # The first chip acts on the top row — the one the reply names (most urgent) — e.g. 記錄付款 prefilled
    # 「已付 建測測量有限公司 5,700 」. Only when something is overdue; then 查看全部 moves to second place.
    primary = (cfg.get("primary_action") or {}).get(ctx["spec"].metric)
    if primary and ranked and ranked[0][1]["late"]:
        name, p = ranked[0]
        item = {"label": _per_lang(primary.get("label"), lang)}
        for key in ("intent", "mode"):
            if key in primary:
                item[key] = primary[key]
        if "prefill" in primary:
            item["prefill"] = _per_lang(primary["prefill"], lang).format(row=name, overdue=plain(p["overdue"]),
                                                                         balance=plain(p["total"]))
        card["actions"] = [item] + card["actions"][:2]
    rows_cfg = cfg.get("rows") or {}
    card["row_tap"] = rows_cfg.get("tap")            # "sheet": the whole row opens it; grey › as the cue
    card["row_swipe"] = rows_cfg.get("swipe")        # "first_row_action": optional shortcut
    card["footer"] = _footer(lang, ctx["sources"], {"list": True, "group_by": None})

    hl: Dict[str, Any] = {"rule": "none", "side": "we_owe_vendors" if vendor else "clients_owe_us"}
    for rule in cfg.get("highlight") or []:
        if rule == "most_urgent" and ranked and ranked[0][1]["late"]:
            name, p = ranked[0]
            hl = {**hl, "rule": "most_urgent", "name": name, "overdue": _say_money(p["overdue"], cur),
                  "days_overdue": p["late"], "overdue_total": _say_money(overdue, cur), "count_overdue": late_people}
            break
        if rule == "all_clear" and not overdue:
            hl = {**hl, "rule": "all_clear", "total": _say_money(value, cur)}
            break
    card["highlight"] = hl
    card["empty"] = _per_lang(cfg.get("empty"), lang) if not overdue else None
    return card


# ── list ──────────────────────────────────────────────────────────────────────

def _pill(r: Dict[str, Any], source: str, days_late: int, lang: str, eng: Any) -> Optional[Dict[str, Any]]:
    pills = _cards().get("pills") or {}
    if source in ("invoices", "payables"):
        bal = eng._f(r.get("balance"))
        key = "overdue" if bal > 0.005 and days_late > 0 else "unpaid" if bal > 0.005 else "paid"
    else:
        key = r.get("status") or ""
    if key not in pills:
        return None
    return {"key": key, "text": _word(f"pill_{key}", lang), "tone": pills[key]}


def list_card(ctx: Dict[str, Any], eng: Any) -> Dict[str, Any]:
    cfg = _type_cfg("list")
    lang, today, source = ctx["lang"], ctx["today"], ctx["source"]
    card = _base("list", None, ctx)
    card["title"] = ctx["title"]
    fields = (cfg.get("fields") or {}).get(source) or {}
    rows_in = list(ctx["rows"])
    order = (cfg.get("sort") or {}).get(source) or (cfg.get("sort") or {}).get("default", "date desc")
    date_key = {"invoices": "date_issued", "jobs": "date_created", "quotations": "date_created"}.get(source, "date")
    if order.startswith("days_overdue"):
        rows_in.sort(key=lambda r: (-eng._days_late(r, today) if eng._f(r.get("balance")) > 0.005 else 1,
                                    -(r.get(date_key) or date.min).toordinal()))
    else:
        rows_in.sort(key=lambda r: r.get(date_key) or date.min, reverse=True)
    names = {"title": "project", "client": "client", "number": "number", "project": "project", "vendor": "vendor",
             "method": "method"}

    labels = _cards().get("labels") or {}

    def field(r: Dict[str, Any], key: str) -> str:
        value = str(r.get(names.get(key, key)) or "")
        if key == "method" and f"method_{value.lower()}" in labels:   # 「cheque」 -> 「支票」
            return _word(f"method_{value.lower()}", lang)
        return value

    value_key = fields.get("value")
    rows = []
    total = 0.0
    for r in rows_in[: (eng._cfg().get("limits") or {}).get("max_rows", 50)]:
        late = eng._days_late(r, today)
        meta_kind = fields.get("meta")
        if meta_kind == "days_overdue":
            meta = _word("days_overdue", lang, days=late) if late and eng._f(r.get("balance")) > 0.005 else \
                _short_date(r.get(date_key), lang)
        elif meta_kind == "due_date":
            meta = _short_date(r.get("due_date"), lang)
        else:
            meta = _short_date(r.get(date_key), lang)
        v = eng._f(r.get({"balance": "balance", "amount": "amount", "total": "total"}.get(value_key or "", ""))) \
            if value_key else None
        if v is not None:
            total += v
        title = field(r, fields.get("title", "project")) or field(r, "number")
        subs = [field(r, k) for k in fields.get("sub", []) if field(r, k)]
        rows.append({"key": r.get("number") or title, "title": title, "sub": " · ".join(subs) or None,
                     "value": v, "text": cash(v) if v is not None else None, "meta": meta,
                     "pill": _pill(r, source, late, lang, eng) if fields.get("pill") else None,
                     "days_overdue": late,
                     "date": (r.get(date_key).isoformat() if r.get(date_key) else None)})
    n = len(ctx["rows"])
    card["title"] = f"{ctx['title']} · {_word('count', lang, n=n)}"
    money = bool(value_key) and ctx["fmt"] == "money"
    card["hero"] = _hero(total, ctx) if money else {"value": n, "text": str(n), "exact": None}
    if not money:
        card["currency"] = None   # the hero is a count: never 「MOP 41」
    card["rows"] = rows
    rcfg = cfg.get("rows") or {}
    card["rows_show"] = rcfg.get("show", 8)
    card["more"] = {"step": rcfg.get("more", 20), "label": _word("show_more", lang, n=rcfg.get("more", 20))}
    card["numbered"] = bool(cfg.get("numbered"))
    card["actions"] = _actions("list", None, ctx["spec_dict"], lang, {"n": n, "source": ctx["source"]})
    card["footer"] = _footer(lang, ctx["sources"], None)
    hl: Dict[str, Any] = {"rule": "none", "count": n, "title": ctx["title"], "period": _period_words(ctx)}
    if money:   # 「今年共 41 筆，合共 MOP 166,100。」
        hl["hero"] = f"{ctx['currency']} {_num(total, ctx)}"
    for rule in cfg.get("highlight") or []:
        if rule == "oldest_overdue":
            late_rows = [r for r in rows if r.get("days_overdue") and (r.get("pill") or {}).get("key") == "overdue"]
            if late_rows:
                top = max(late_rows, key=lambda r: r["days_overdue"])
                hl = {**hl, "rule": "oldest_overdue", "name": top["title"], "days_overdue": top["days_overdue"],
                      "amount": f"{ctx['currency']} {top['text']}" if top.get("text") else None}
                break
    card["highlight"] = hl
    return card


# ── The reply sentence ────────────────────────────────────────────────────────

def sentence(card: Dict[str, Any], lang: str, cantonese: bool = False) -> Optional[str]:
    """The sentence above a card, from `cards.sentences`: exactly the highlight, nothing else."""
    hl = card.get("highlight") or {}
    rule = hl.get("rule") or "none"
    side_vendor = hl.get("side") == "we_owe_vendors"
    key = {"most_urgent": "most_urgent_vendors" if side_vendor else "most_urgent",
           "all_clear": "all_clear_vendors" if side_vendor else "all_clear"}.get(rule, rule)
    if rule == "none" and card.get("type") == "list":
        key = "none_list_money" if hl.get("hero") else "none_list"
    if rule == "mover":
        key = "mover" if hl.get("pct") is not None else "mover_flat"
    templates = (_cards().get("sentences") or {})
    entry = templates.get(key) or {}
    voice = "cantonese" if cantonese and lang == "traditional_chinese" else lang
    template = entry.get(voice) or entry.get(lang) or entry.get("english")
    if not template:
        return None
    period = hl.get("period") or ""
    all_time = (card.get("period") or {}).get("id") in ("all", "") or not period
    words = (templates.get("more_words") or {}).get(voice) or ["higher", "lower"]
    values = {**hl, "title": hl.get("title") or card.get("title", ""),
              "period": "" if all_time else (period if lang != "english" else period.lower()),
              "pct": f"{abs(hl.get('pct') or 0):.0f}", "more": words[0] if hl.get("direction") == "up" else words[1],
              "vs": hl.get("vs") or "", "n": hl.get("count") or len(card.get("rows") or []),
              "hero": hl.get("hero") or (card.get("hero") or {}).get("text", ""),
              "mover": ((templates.get("mover_words") or {}).get(voice) or ["rise", "drop"])[0 if hl.get("mover_up") else 1]}
    try:
        text = template.format(**values)
    except (KeyError, IndexError):
        return None
    if all_time and rule == "none" and lang != "english":
        text = ("目前" if voice != "cantonese" else "而家") + text
    return " ".join(text.split()) if lang == "english" else text.strip()


# ── Entry point ───────────────────────────────────────────────────────────────

BUILDERS: Dict[str, Callable[..., Dict[str, Any]]] = {}


def build(ctx: Dict[str, Any], eng: Any, intent: str = "report:query") -> Optional[Dict[str, Any]]:
    """The card for this report (or None = text only)."""
    rule = select_card(intent, ctx["spec_dict"])
    if not rule:
        return None
    kind, variant = rule.get("card"), rule.get("variant")
    if kind == "metric":
        return metric_card(variant, ctx, eng)
    if kind == "breakdown":
        return breakdown_card(variant, ctx, eng)
    if kind == "list":
        return list_card(ctx, eng)
    return None
