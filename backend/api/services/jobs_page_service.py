"""The 工作 tab: job rows with their derived stage, grouped and counted.

`GET /agent/dashboard/jobs/page` (rows) and `GET /agent/dashboard/jobs/page/summary` (counts)
in main_server.py. Stages come from finance_agent/services/job_stage.py — the same function
the report engine uses. Labels and rules: omni-staged.yaml -> jobs_page.

Year scope (by creation date): closed jobs only in their own year; open jobs also from earlier
years (tagged `is_prior_year`); search ignores the year.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from finance_agent.services.job_stage import OPEN_STAGES, follow_up_days, stages_for
from finance_agent.services.report_cards import compact, plain
from util_services.prompt_registry import jobs_page_config

_LANGS = {"en": "english", "zh-hant": "traditional_chinese", "zh-hans": "simplified_chinese"}
VIEWS = ("open", "overdue", "follow_up", "closed", "all") + OPEN_STAGES
SORTS = ("urgency", "updated", "due", "amount", "completed")


def language(code: Optional[str]) -> str:
    """App language code (en / zh-Hant / zh-Hans) -> the YAML's language key."""
    return _LANGS.get((code or "").lower(), "traditional_chinese")


def _text(entry: Any, lang: str, **args: Any) -> str:
    if isinstance(entry, dict):
        entry = entry.get(lang) or entry.get("english") or ""
    return str(entry or "").format(**args)


def _date(d: date, lang: str, today: date) -> str:
    """12月10日 / Dec 10 this year; 2025年12月18日 / Dec 18, 2025 otherwise."""
    if lang == "english":
        return d.strftime("%b %-d") if d.year == today.year else d.strftime("%b %-d, %Y")
    return f"{d.month}月{d.day}日" if d.year == today.year else f"{d.year}年{d.month}月{d.day}日"


def _month_label(year: int, month: int, lang: str, selected_year: int) -> str:
    if lang == "english":
        name = date(year, month, 1).strftime("%B")
        return name if year == selected_year else f"{name} {year}"
    return f"{month}月" if year == selected_year else f"{year}年{month}月"


def _money_total(value: float, lang: str) -> str:
    """Group-header totals: MOP 62,000; from 100,000 compact (MOP 214.9 萬)."""
    return f"MOP {compact(value, lang) if value >= 100000 else plain(value)}"


# ── Rows ──────────────────────────────────────────────────────────────────────

def _load(today: date) -> List[Dict[str, Any]]:
    """Every job with its stage (one pass over the stores)."""
    from finance_agent.services.report_engine import load_facts
    facts = load_facts(today)
    stages = stages_for(facts, today)
    updated: Dict[str, date] = {}
    for kind in ("quotations", "invoices", "receipts"):
        for r in facts[kind]:
            d = r.get("date_issued") or r.get("date_created") or r.get("date")
            if r.get("job_no") and d:
                updated[r["job_no"]] = max(updated.get(r["job_no"], d), d)
    vendor: Dict[str, Dict[str, bool]] = {}
    for b in facts["payables"]:
        v = vendor.setdefault(b.get("job_no") or "", {"bills": False, "unpaid": False, "owed": 0.0})
        v["bills"] = True
        v["unpaid"] = v["unpaid"] or b.get("unpaid", False)
        if b.get("unpaid"):
            v["owed"] += max(b.get("balance") or 0.0, 0.0)
    from storage.tinydb_job_store import job_db
    ids = {j.get("job_no"): j.get("id") for j in job_db.list_all()}
    rows = []
    for j in facts["jobs"]:
        s = stages.get(j["number"])
        if not s:
            continue
        created = j.get("date_created")
        rows.append({**s, "job": j, "id": ids.get(j["number"]), "created": created,
                     "vendor": vendor.get(j["number"], {"bills": False, "unpaid": False, "owed": 0.0}),
                     "updated": max(filter(None, [updated.get(j["number"]), created, j.get("date_completed")]),
                                    default=None)})
    return rows


def _item(r: Dict[str, Any], lang: str, today: date, year: Optional[int], group: Optional[str]) -> Dict[str, Any]:
    cfg = jobs_page_config()
    j = r["job"]
    detail = ""
    if r["detail"]:
        details = cfg.get("details", {})
        key = r["detail"]
        if r["detail_args"].get("n") == 0 and f"{key}_today" in details:
            key = f"{key}_today"   # "今日建立", not "0 日前建立"
        args = {k: (_date(v, lang, today) if isinstance(v, date) else v) for k, v in r["detail_args"].items()}
        detail = _text(details.get(key), lang, **args)
    created = r["created"]
    return {
        "id": r["id"],
        "job_no": j["number"],
        "project": j.get("project") or "",
        "client": j.get("client") or None,
        "job_type": j.get("job_type") or None,
        "group": group,
        "stage": r["stage"],
        "stage_label": _text(cfg.get("labels", {}).get(r["stage"]), lang),
        "stage_detail": detail or None,
        "tone": r["tone"],
        "needs_follow_up": r["needs_follow_up"],
        "is_prior_year": bool(year and created and created.year < year and r["stage"] != "closed"),
        "amount": round(r["amount"]) if r["amount"] else None,
        "amount_is_draft": r["amount_is_draft"],
        # Own line under the stage: 「供應商單逾期 N 日」 (a reason for 已逾期).
        "vendor_overdue": _text(cfg.get("details", {}).get("vendor_overdue"), lang, n=r["vendor_overdue_days"])
        if r.get("vendor_overdue_days") is not None else None,
        "quo_no": r.get("quo_no"),
        "due_date": j["due_date"].isoformat() if j.get("due_date") else None,
        "completed_at": j["date_completed"].isoformat() if j.get("date_completed") else None,
    }


def _in_year(r: Dict[str, Any], year: int) -> bool:
    return bool(r["created"] and r["created"].year == year)


def _scoped(rows: List[Dict[str, Any]], year: Optional[int], start: Optional[date], end: Optional[date]):
    """(rows in the period, open rows from before it)."""
    if start and end:
        inside = [r for r in rows if r["created"] and start <= r["created"] <= end]
        before = [r for r in rows if r["created"] and r["created"] < start and r["stage"] != "closed"]
    elif year:
        inside = [r for r in rows if _in_year(r, year)]
        before = [r for r in rows if r["created"] and r["created"].year < year and r["stage"] != "closed"]
    else:   # 全部: every year
        inside, before = list(rows), []
    return inside, before


def _filter(rows, job_type: Optional[str], client: Optional[str], vendor: Optional[str] = None):
    """Sheet filters. vendor: "bills" = has vendor bills, "unpaid" = still owes a vendor."""
    if vendor in ("bills", "unpaid"):
        rows = [r for r in rows if r["vendor"][vendor]]
    if job_type:
        rows = [r for r in rows if (r["job"].get("job_type") or "").upper() == job_type.upper()]
    if client:
        rows = [r for r in rows if (r["job"].get("client") or "") == client]
    return rows


def _selected(inside, before, view: str, stages: Optional[List[str]], follow_up_only: bool):
    """Rows for a view: open views also show earlier years' open jobs; closed is strictly scoped."""
    if stages:
        picked = [r for r in inside + before if r["stage"] in stages and (r["stage"] != "closed" or r in inside)]
    elif view == "closed":
        picked = [r for r in inside if r["stage"] == "closed"]
    elif view == "all":
        picked = inside + before
    elif view == "overdue":
        picked = [r for r in inside + before if _late(r)]
    elif view == "follow_up":
        picked = [r for r in inside + before if r["needs_follow_up"]]
    elif view in OPEN_STAGES:
        picked = [r for r in inside + before if r["stage"] == view]
    else:   # open
        picked = [r for r in inside + before if r["stage"] != "closed"]
    if follow_up_only:
        picked = [r for r in picked if r["needs_follow_up"]]
    return picked


def _late(r) -> bool:
    """Past a date (已逾期): a client invoice or a vendor bill past due, or work past its deadline."""
    return r["tone"] == "critical" or r.get("vendor_overdue_days") is not None


# 已逾期's sections, one per kind of lateness; a job late two ways sits in the first that matches.
_OVERDUE_REASONS = ("client_overdue", "past_deadline", "vendor_overdue")


def _overdue_reasons(r) -> List[str]:
    """Every way a job is late, in _OVERDUE_REASONS order."""
    late = {"client_overdue": r["overdue"], "past_deadline": r.get("past_deadline"),
            "vendor_overdue": r.get("vendor_overdue_days") is not None}
    return [k for k in _OVERDUE_REASONS if late[k]]


def _overdue_reason(r) -> Optional[str]:
    return next(iter(_overdue_reasons(r)), None)


def _by_reason(rows, sort: str, lang: str) -> List[Tuple[Dict[str, Any], List]]:
    """已逾期's list: 「客戶逾期未付 (4)」「已過交期 (1)」「欠供應商逾期 (2)」, not by stage."""
    cfg = jobs_page_config().get("groups", {})
    out = []
    for reason in _OVERDUE_REASONS:
        rs = [r for r in rows if _overdue_reason(r) == reason]
        if rs:
            rs = sorted(rs, key=_urgency_key) if sort == "urgency" else _sorted(rs, sort)
            out.append(({"id": reason, "label": _text(cfg.get(reason), lang), "count": len(rs)}, rs))
    return out


def _urgency_key(r):
    """Overdue first (most days late first), then needs-follow-up (longest waiting first),
    then the rest by their date (soonest due / deadline first)."""
    rank = 0 if _late(r) else 1 if r["needs_follow_up"] else 2
    days = max(r["days"] or 0, r.get("vendor_overdue_days") or 0) if rank == 0 else (r["days"] or 0)
    return (rank, -days, r.get("since") or date.max)


def _due_key(r):
    d = r["job"].get("due_date")
    return (d is None, d or date.max)


def _sorted(rows, sort: str):
    if sort == "updated":
        return sorted(rows, key=lambda r: r["updated"] or date.min, reverse=True)
    if sort == "due":
        return sorted(rows, key=_due_key)
    if sort == "amount":
        return sorted(rows, key=lambda r: r["amount"] or 0, reverse=True)
    if sort == "completed":
        return sorted(rows, key=lambda r: (r["job"].get("date_completed") or date.min, r["job"]["number"]), reverse=True)
    return rows


# Lists that mix stages are split into one section per stage, closest to money first:
# 待收款 → 待開發票 → 進行中 → 待客戶簽回 → 待我簽署 → 待開報價 → 已完成.
_CATEGORY_ORDER = ("to_collect", "to_invoice", "in_progress", "awaiting_signature", "to_sign", "to_quote", "closed")


def _by_stage(rows, sort: str, lang: str) -> List[Tuple[Dict[str, Any], List]]:
    """One section per stage ("待收款 (4)"); rows inside follow the chosen sort."""
    labels = jobs_page_config().get("labels") or {}
    out = []
    for stage in _CATEGORY_ORDER:
        rs = [r for r in rows if r["stage"] == stage]
        if not rs:
            continue
        if sort == "urgency":
            rs = sorted(rs, key=_urgency_key) if stage != "closed" else _sorted(rs, "completed")
        else:
            rs = _sorted(rs, sort)
        out.append(({"id": stage, "label": _text(labels.get(stage), lang), "count": len(rs)}, rs))
    return out


def _groups(rows, view: str, sort: str, lang: str, year: Optional[int],
            multi_stage: bool = False) -> List[Tuple[Dict[str, Any], List]]:
    cfg = jobs_page_config().get("groups", {})
    if view == "overdue":   # by what is late, not by stage
        return _by_reason(rows, sort, lang)
    if multi_stage and view != "closed":   # every tile's list, one section per stage
        return _by_stage(rows, sort, lang)
    if view == "closed" and sort == "completed":
        months: Dict[Tuple[int, int], List] = {}
        for r in _sorted(rows, "completed"):
            d = r["job"].get("date_completed") or r["created"] or date.min
            months.setdefault((d.year, d.month), []).append(r)
        out = []
        for (y, m), rs in months.items():
            total = sum(r["amount"] or 0 for r in rs)
            out.append(({"id": f"{y}-{m:02d}", "label": _month_label(y, m, lang, year or y), "count": len(rs),
                         "total": round(total), "total_text": _money_total(total, lang)}, rs))
        return out
    if sort == "urgency" and view != "closed":
        follow = sorted([r for r in rows if r["needs_follow_up"]], key=_urgency_key)
        rest = sorted([r for r in rows if not r["needs_follow_up"] and r["stage"] != "closed"], key=_due_key)
        closed = _sorted([r for r in rows if r["stage"] == "closed"], "completed")
        days = follow_up_days()
        out = []
        if follow:
            out.append(({"id": "follow_up", "label": _text(cfg.get("follow_up"), lang), "count": len(follow),
                         "caption": _text((cfg.get("follow_up") or {}).get("caption"), lang, days=days)}, follow))
        if rest:
            out.append(({"id": "other_open", "label": _text(cfg.get("other_open"), lang), "count": len(rest),
                         "caption": _text((cfg.get("other_open") or {}).get("caption"), lang)}, rest))
        if closed:   # 全部 / a sheet pick that includes 已完成
            label = (jobs_page_config().get("labels") or {}).get("closed")
            out.append(({"id": "closed", "label": _text(label, lang), "count": len(closed)}, closed))
        return out
    return [({"id": "all", "label": None, "count": len(rows)}, _sorted(rows, sort))]


def jobs_page(*, year: Optional[int] = None, start: Optional[str] = None, end: Optional[str] = None,
              view: str = "open", stages: Optional[List[str]] = None, follow_up_only: bool = False,
              job_type: Optional[str] = None, client: Optional[str] = None, sort: Optional[str] = None,
              vendor: Optional[str] = None, q: Optional[str] = None, lang_code: Optional[str] = None, today: Optional[date] = None) -> Dict[str, Any]:
    """Rows for the 工作 tab, grouped (see the module docstring for the year rules)."""
    today = today or date.today()
    lang = language(lang_code)
    view = view if view in VIEWS else "open"
    stages = [s for s in (stages or []) if s in OPEN_STAGES + ("closed",)] or None
    sort = sort if sort in SORTS else ("completed" if view == "closed" else "urgency")
    rows = _filter(_load(today), job_type, client, vendor)
    s, e = _period(start, end)
    if year == 0:   # 全部 (every year)
        year = None
    elif not (s and e) and year is None:
        year = today.year

    if q:   # search ignores the year: this year's matches first, then the rest under 其他年份
        needle = q.strip().lower()
        hits = [r for r in rows if needle in " ".join(
            [r["job"].get("project") or "", r["job"].get("client") or "", r["job"]["number"]]).lower()]
        hits = sorted(hits, key=lambda r: r["created"] or date.min, reverse=True)
        mine = [r for r in hits if year is None or _in_year(r, year)]
        other = [r for r in hits if r not in mine]
        cfg = jobs_page_config().get("groups", {})
        groups = [({"id": "results", "label": _text(cfg.get("results"), lang), "count": len(mine)}, mine)]
        if other:
            groups.append(({"id": "other_years", "label": _text(cfg.get("other_years"), lang),
                            "count": len(other)}, other))
    else:
        inside, before = _scoped(rows, year, s, e)
        # Every tile's list is split by stage ("待收款 (10)"); 已完成 keeps its month sections.
        groups = _groups(_selected(inside, before, view, stages, follow_up_only), view, sort, lang, year,
                         multi_stage=True)

    items = [_item(r, lang, today, year, g["id"]) for g, rs in groups for r in rs]
    return {"groups": [g for g, rs in groups if rs], "items": items, "view": view, "sort": sort,
            "year": year, "total": len(items)}


def _period(start: Optional[str], end: Optional[str]) -> Tuple[Optional[date], Optional[date]]:
    try:
        return (date.fromisoformat(start), date.fromisoformat(end)) if start and end else (None, None)
    except ValueError:
        return None, None


def jobs_summary(*, year: Optional[int] = None, start: Optional[str] = None, end: Optional[str] = None,
                 view: str = "open", stages: Optional[List[str]] = None, follow_up_only: bool = False,
                 job_type: Optional[str] = None, client: Optional[str] = None,
                 vendor: Optional[str] = None, today: Optional[date] = None) -> Dict[str, Any]:
    """The year card, the chip counts and `result_count` for the filter sheet's draft filters."""
    today = today or date.today()
    all_rows = _load(today)
    s, e = _period(start, end)
    if year == 0:   # 全部 (every year)
        year = None
    elif not (s and e) and year is None:
        year = today.year
    rows = _filter(all_rows, job_type, client, vendor)
    inside, before = _scoped(rows, year, s, e)
    open_rows = [r for r in inside + before if r["stage"] != "closed"]
    year_closed = sum(1 for r in inside if r["stage"] == "closed")
    chips = {"open": len(open_rows),
             "follow_up": sum(1 for r in open_rows if r["needs_follow_up"]),
             **{st: sum(1 for r in open_rows if r["stage"] == st) for st in OPEN_STAGES},
             "closed": year_closed,
             "all": len(inside) + len(before)}
    years: Dict[int, int] = {}
    for r in all_rows:
        if r["created"]:
            years[r["created"].year] = years.get(r["created"].year, 0) + 1
    stages = [x for x in (stages or []) if x in OPEN_STAGES + ("closed",)] or None
    view = view if view in VIEWS else "open"
    return {
        "year": year, "is_current_year": year == today.year,
        "year_total": len(inside), "year_closed": year_closed, "year_open": len(inside) - year_closed,
        "prior_year_open": len(before),
        "chips": chips,
        "years": [{"year": y, "total": n} for y, n in sorted(years.items(), reverse=True)],
        "clients": sorted({r["job"].get("client") for r in all_rows if r["job"].get("client")}),
        "result_count": len(_selected(inside, before, view, stages, follow_up_only)),
        "follow_up_days": follow_up_days(),
    }


# ── Tiles (the 工作 tab's grid) ───────────────────────────────────────────────

# Tiles that show a money total: only where the money is real (invoiced / to invoice). Quoted
# money isn't real until it is invoiced (user, 2026-12-16), so the signing stages show their wait.
_MONEY_TILES = ("to_collect", "to_invoice")


def jobs_tiles(today: Optional[date] = None) -> Dict[str, Any]:
    """The grid: 已逾期, one tile per open stage and 未付供應商, counted over EVERY year
    (open work is open whatever year it started), and the rows under the grid (未完成工作 =
    the `open` tile's count, 已完成 this year, 全部工作). Same stages as the lists (derive_stage)."""
    today = today or date.today()
    rows = _load(today)
    open_rows = [r for r in rows if r["stage"] != "closed"]

    def tile(tile_id: str, picked: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Each tile's one-line note: money where it is real (待收款 / 待開發票), plus what makes it
        urgent (oldest wait for the signing stages, the next / missed deadlines for 進行中)."""
        out: Dict[str, Any] = {"id": tile_id, "count": len(picked)}
        if tile_id == "overdue":
            # What is in it, matching the red counts on the tiles below (a job late two ways
            # counts in both): 「4 項待收款 · 2 項未付供應商 · 1 項已過交期」.
            for reason in _OVERDUE_REASONS:
                out[reason] = sum(1 for r in picked if reason in _overdue_reasons(r))
            return out
        if tile_id in _MONEY_TILES:
            out["amount"] = round(sum(r["amount"] or 0 for r in picked))
        if tile_id in ("to_quote", "to_sign", "awaiting_signature") and picked:
            out["oldest_days"] = max(r["days"] or 0 for r in picked)
        if tile_id == "in_progress":
            deadlines = [r["job"].get("due_date") for r in picked if r["job"].get("due_date")]
            out["late"] = sum(1 for d in deadlines if d < today)
            upcoming = sorted(d for d in deadlines if d >= today)
            out["next_deadline"] = upcoming[0].isoformat() if upcoming else None
        if tile_id == "to_collect":
            out["overdue"] = sum(1 for r in picked if r["overdue"])
        if tile_id == "follow_up":
            out["critical"] = sum(1 for r in picked if _late(r))
        return out

    # 已逾期 covers closed jobs too when a vendor bill on them is overdue. Every red number on
    # the tiles below (逾期 invoices / bills, 已過交期) adds up to it.
    tiles = [tile("overdue", [r for r in rows if _late(r)]),
             tile("follow_up", [r for r in rows if r["needs_follow_up"]]),
             tile("open", open_rows)]
    tiles += [tile(st, [r for r in open_rows if r["stage"] == st]) for st in OPEN_STAGES]
    # Money we still owe vendors (the mirror of 待收款): any job, open or closed.
    owing = [r for r in rows if r["vendor"]["unpaid"]]
    tiles.append({"id": "vendor_unpaid", "count": len(owing),
                  "amount": round(sum(r["vendor"]["owed"] for r in owing)),
                  "overdue": sum(1 for r in owing if r.get("vendor_overdue_days") is not None)})
    years = sorted({r["created"].year for r in rows if r["created"]}, reverse=True)
    return {
        "tiles": tiles,
        "closed_this_year": sum(1 for r in rows if r["stage"] == "closed" and _in_year(r, today.year)),
        "vendor_unpaid": sum(1 for r in rows if r["vendor"]["unpaid"]),
        "all": len(rows),
        "year": today.year,
        "years": years,
        "follow_up_days": follow_up_days(),
    }
