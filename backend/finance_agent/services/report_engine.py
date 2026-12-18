"""report:query — business numbers from jobs, quotations, invoices and receipts.

    question --LLM (finance.report_spec)--> ReportSpec
    ReportSpec --Python (this module)-----> ReportResult (every number)
    ReportResult --LLM (finance.report_answer)--> 1–2 sentence answer
    ReportResult --render rules (YAML)----> optional report block (table / bar / line / kpi_compare)

What can be measured, the periods, groupings, render rules and labels all come
from omni-staged.yaml -> workflows[report:query].report. The LLM never computes
a number: it only describes the report and phrases the computed facts.

Definitions (same as the rest of the app):
  revenue (收入) = money received: receipts, by receipt date.
  an invoice's balance = its total minus the receipts that reference it (inv_ref);
  unpaid = sent (not a CREATED draft) with balance > 0.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from storage.tinydb_invoice_store import invoice_db
from storage.tinydb_job_store import job_db
from storage.tinydb_quotation_store import quotation_db
from storage.tinydb_receipt_store import receipt_db
from storage.tinydb_payable_store import payable_db
from util_services.llm_wrapper import invoke_llm
from util_services.prompt_registry import get_prompt, report_config
from finance_agent.services import report_cards

logger = logging.getLogger(__name__)

MACAU = timezone(timedelta(hours=8))


def _term() -> int:
    """Days a client (or we) have to pay when the record has no due date of its own (payment_terms)."""
    from finance_agent.services import payment_terms
    return payment_terms.default_days()
# Understanding the question is where a wrong reading gives a confidently wrong number, so reports
# use a stronger model than the general workflow one (gpt-5.4-nano misread e.g. 被重做 / "2024 vs 2023").
DEFAULT_REPORT_MODEL = "anthropic/claude-haiku-5.5"


def report_model() -> str:
    import os
    from dotenv import load_dotenv
    load_dotenv()
    return os.getenv("REPORT_LLM_MODEL") or DEFAULT_REPORT_MODEL


# ── Spec (filled by the LLM) ──────────────────────────────────────────────────

class ReportFilters(BaseModel):
    client: Optional[str] = Field(default=None, description="Client / company name as the user wrote it.")
    job_type: Optional[Literal["DESIGN", "INSPECTION"]] = Field(default=None, description="設計 = DESIGN, 檢測 = INSPECTION.")
    project: Optional[str] = Field(default=None, description="A place or project word to match (e.g. 美高梅).")
    vendor: Optional[str] = Field(default=None, description="Vendor / subcontractor name as the user wrote it.")


class ReportSpec(BaseModel):
    metric: str = Field(description="One metric id from the list in the instructions.")
    condition: Optional[str] = Field(default=None, description="One condition id, or null.")
    period: str = Field(default="", description="One period id; empty = the metric's default.")
    start: Optional[str] = Field(default=None, description="custom period start, YYYY-MM-DD.")
    end: Optional[str] = Field(default=None, description="custom period end, YYYY-MM-DD.")
    compare: Literal["none", "previous_period", "same_period_last_year"] = "none"
    group_by: Optional[str] = Field(default=None, description="One dimension id, or null.")
    top_n: Optional[int] = Field(default=None, description="Top N rows (e.g. top 5 clients), or null.")
    list: bool = Field(default=False, description="True when the user wants to see the records.")
    filters: ReportFilters = Field(default_factory=ReportFilters)
    voice: Literal["written", "cantonese"] = Field(
        default="written", description="cantonese = the question is spoken Cantonese (仲 / 幾多 / 嘅 …); else written.")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _cfg() -> Dict[str, Any]:
    return report_config()


def _label(group: str, key: str, lang: str) -> str:
    entry = (_cfg().get("labels", {}).get(group, {}) or {}).get(key)
    if isinstance(entry, dict):
        return entry.get(lang) or entry.get("english") or key
    return key


def _f(value: Any) -> float:
    try:
        return float(str(value or 0).replace(",", ""))
    except ValueError:
        return 0.0


def _local_date(value: Any) -> Optional[date]:
    """A stored date / ISO timestamp as a Macau calendar date."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        if "T" in text:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if dt.tzinfo:
                dt = dt.astimezone(MACAU)
            return dt.date()
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _squash(text: Any) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def money(value: float, currency: str = "MOP") -> str:
    whole = abs(value - round(value)) < 0.005
    return f"{currency} {value:,.0f}" if whole else f"{currency} {value:,.2f}"


def _fmt(value: float, kind: str) -> str:
    return money(value, _cfg().get("currency", "MOP")) if kind == "money" else f"{value:,.0f}"


# ── Periods ───────────────────────────────────────────────────────────────────

def _month_end(y: int, m: int) -> date:
    return date(y, m, monthrange(y, m)[1])


def _add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, monthrange(y, m)[1]))


def resolve_period(spec: ReportSpec, today: date) -> Tuple[Optional[date], Optional[date], str]:
    """(start, end, period id); (None, None, "all") = all time."""
    p = spec.period or ""
    q_start = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
    monday = today - timedelta(days=today.weekday())
    table = {
        "today": (today, today),
        "this_week": (monday, monday + timedelta(days=6)),
        "last_week": (monday - timedelta(days=7), monday - timedelta(days=1)),
        "this_month": (today.replace(day=1), _month_end(today.year, today.month)),
        "last_month": (_add_months(today.replace(day=1), -1), today.replace(day=1) - timedelta(days=1)),
        "this_quarter": (q_start, _add_months(q_start, 3) - timedelta(days=1)),
        "last_quarter": (_add_months(q_start, -3), q_start - timedelta(days=1)),
        "this_year": (date(today.year, 1, 1), date(today.year, 12, 31)),
        "last_year": (date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)),
        "ytd": (date(today.year, 1, 1), today),
        "next_7_days": (today, today + timedelta(days=7)),
        "next_30_days": (today, today + timedelta(days=30)),
    }
    if p in table:
        s, e = table[p]
        return s, e, p
    if p == "custom" and (spec.start or spec.end):
        s = _local_date(spec.start) or date(1900, 1, 1)
        e = _local_date(spec.end) or today
        return min(s, e), max(s, e), "custom"
    return None, None, "all"


def _previous(start: date, end: date, mode: str) -> Tuple[date, date]:
    """The comparison window: the period before (same shape), or a year earlier."""
    if mode == "same_period_last_year":
        return _add_months(start, -12), _add_months(end, -12)
    if start.day == 1:   # whole months (month / quarter / year / to-date of them): shift by months
        months = (end.year - start.year) * 12 + end.month - start.month + 1
        return _add_months(start, -months), _add_months(end, -months)
    length = (end - start).days + 1
    return start - timedelta(days=length), end - timedelta(days=length)


def _period_text(start: Optional[date], end: Optional[date], pid: str, lang: str) -> str:
    if pid not in ("custom", "all") and pid:
        return _label("periods", pid, lang)
    if start is None:
        return _label("periods", "all", lang)
    if start.month == 1 and start.day == 1 and end == date(start.year, 12, 31):
        return f"{start.year}"
    return f"{start.isoformat()} – {end.isoformat()}"


# ── Facts (one read of each store) ────────────────────────────────────────────

def load_facts(today: date) -> Dict[str, List[Dict[str, Any]]]:
    from api.services.quotation_document_service import is_signed   # our signature (quotation_fields.signed)
    quotes: Dict[str, Dict[str, Any]] = {}
    for r in quotation_db.list_all():
        q = r.get("quo_no")
        if not q or q in quotes:
            continue
        quotes[q] = {"number": q, "job_no": r.get("job_no"), "client": r.get("client_name") or "",
                     "project": r.get("project_name") or "", "total": _f(r.get("total_amount")),
                     "status": (r.get("status") or "CREATED").upper(), "revision": int(_f(r.get("revision"))),
                     "signed": is_signed(q),
                     "date_created": _local_date(r.get("date_created")), "date_issued": _local_date(r.get("date_issued"))}

    receipts = []
    paid: Dict[str, float] = {}
    for r in receipt_db.list_all():
        amount = _f(r.get("amount_mop"))
        paid[r.get("inv_ref") or ""] = paid.get(r.get("inv_ref") or "", 0.0) + amount
        receipts.append({"number": r.get("rec_no"), "inv_no": r.get("inv_ref"), "client": r.get("received_from") or "",
                         "project": r.get("project_name") or "", "amount": amount, "date": _local_date(r.get("date")),
                         "method": (r.get("check_number") or "").strip(), "bank": r.get("bank_name") or ""})

    invoices: Dict[str, Dict[str, Any]] = {}
    for r in invoice_db.list_all():
        n = r.get("inv_no")
        if not n or n in invoices:
            continue
        quo = quotes.get(r.get("quo_ref") or "")
        total = _f(r.get("total_amount"))
        balance = round(total - paid.get(n, 0.0), 2)
        status = (r.get("status") or "CREATED").upper()
        issued = _local_date(r.get("date_issued") or r.get("date_created"))
        due = _local_date(r.get("due_date")) or (issued + timedelta(days=_term()) if issued else None)
        invoices[n] = {"number": n, "job_no": quo["job_no"] if quo else None, "client": r.get("client_name") or "",
                       "project": r.get("project_name") or "", "total": total, "balance": balance,
                       "date_issued": issued, "due_date": due, "status": status,
                       "unpaid": status != "CREATED" and balance > 0.005,
                       "overdue": status != "CREATED" and balance > 0.005 and due is not None and due < today}

    inv_count: Dict[str, int] = {}
    for inv in invoices.values():
        if inv["job_no"]:
            inv_count[inv["job_no"]] = inv_count.get(inv["job_no"], 0) + 1
    job_of_rec = {inv["number"]: inv["job_no"] for inv in invoices.values()}
    for rec in receipts:
        rec["job_no"] = job_of_rec.get(rec["inv_no"])

    jobs = []
    for j in job_db.list_all():
        status = (j.get("status") or "NEW").upper()
        jobs.append({"number": j.get("job_no"), "project": j.get("title") or "", "client": j.get("client") or "",
                     "job_type": (j.get("job_type") or "").upper(), "status": status,
                     "quotation_status": (j.get("quotation_status") or "").upper(),
                     "date_created": _local_date(j.get("date_created")),
                     "date_completed": _local_date(j.get("date_completed")),
                     "due_date": _local_date(j.get("due_date")),
                     "invoice_count": inv_count.get(j.get("job_no"), 0)})
    # Vendor side: bills for subcontracted work (應付) and what was paid on them (已付).
    vpaid: Dict[str, float] = {}
    vendor_payments = []
    for p in payable_db.payments():
        amount = _f(p.get("amount"))
        vpaid[p.get("pay_ref") or ""] = vpaid.get(p.get("pay_ref") or "", 0.0) + amount
        vendor_payments.append({"number": p.get("pay_ref"), "job_no": p.get("job_no"), "vendor": p.get("vendor_name") or "",
                                "amount": amount, "date": _local_date(p.get("date")), "method": p.get("method") or ""})
    payables = []
    for b in payable_db.bills():
        amount = _f(b.get("amount"))
        balance = round(amount - vpaid.get(b.get("pay_no") or "", 0.0), 2)
        due = _local_date(b.get("due_date")) or (
            _local_date(b.get("date")) + timedelta(days=_term()) if _local_date(b.get("date")) else None)
        payables.append({"number": b.get("pay_no"), "job_no": b.get("job_no"), "vendor": b.get("vendor_name") or "",
                         "description": b.get("description") or "", "amount": amount, "balance": balance,
                         "date": _local_date(b.get("date")), "due_date": due, "unpaid": balance > 0.005,
                         "overdue": balance > 0.005 and due is not None and due < today})

    job_by_no = {j["number"]: j for j in jobs}
    for rows in (list(quotes.values()), list(invoices.values()), receipts, payables, vendor_payments):
        for r in rows:
            job = job_by_no.get(r.get("job_no")) or {}
            r["job_type"] = job.get("job_type", "")
            r.setdefault("client", job.get("client", ""))
            r.setdefault("project", job.get("project", ""))
    for r in jobs:
        r["job_no"] = r["number"]
    facts = {"jobs": jobs, "quotations": list(quotes.values()), "invoices": list(invoices.values()),
             "receipts": receipts, "payables": payables, "vendor_payments": vendor_payments}
    # The same stage the 工作 tab shows (jobs_page in the YAML) — "open" / "in progress" mean one thing everywhere.
    from finance_agent.services.job_stage import stages_for
    stages = stages_for(facts, today)
    for r in jobs:
        r["stage"] = stages.get(r["number"], {}).get("stage")
    return facts


CONDITIONS = {
    "unpaid": lambda r: r.get("unpaid", False),
    "overdue": lambda r: r.get("overdue", False),
    "completed": lambda r: r.get("status") == "COMPLETED",
    "open": lambda r: r.get("stage") not in (None, "closed"),
    "in_progress": lambda r: r.get("stage") == "in_progress",
    "staged_payment": lambda r: r.get("invoice_count", 0) > 1,
    "revised": lambda r: r.get("revision", 0) > 0,
    "accepted": lambda r: r.get("status") == "ACCEPTED",
}


def _filtered(rows, spec: ReportSpec, metric: Dict[str, Any], start, end):
    conds = [c for c in (metric.get("where"), spec.condition) if c and c in CONDITIONS]
    f = spec.filters
    client = _squash(f.client)
    project = _squash(f.project)
    vendor = _squash(f.vendor)
    out = []
    for r in rows:
        if any(not CONDITIONS[c](r) for c in conds):
            continue
        if client and client not in _squash(r.get("client")):
            continue
        if project and project not in _squash(r.get("project")):
            continue
        if vendor and vendor not in _squash(r.get("vendor")):
            continue
        if f.job_type and r.get("job_type") != f.job_type:
            continue
        if start is not None:
            d = r.get(metric["date"])
            if d is None or not (start <= d <= end):
                continue
        out.append(r)
    return out


def _metric_rows(facts, spec: ReportSpec, metric_id: str, start, end):
    """(metric definition, rows) — a formula metric ([a, b] = a − b) becomes signed rows
    (`_v` value, `_d` date), so periods, grouping and comparisons work on it unchanged."""
    metrics = _cfg().get("metrics", {})
    metric = metrics[metric_id]
    if "formula" not in metric:
        return metric, _filtered(facts[metric["source"]], spec, metric, start, end)
    plain = spec.model_copy(update={"condition": None})
    rows = []
    for sign, part_id in zip((1, -1), metric["formula"]):
        part = metrics[part_id]
        for r in _filtered(facts[part["source"]], plain, part, start, end):
            rows.append({**r, "_v": sign * _f(r.get(part.get("value"))), "_d": r.get(part["date"])})
    return {**metric, "source": "formula", "agg": "sum", "value": "_v", "date": "_d"}, rows


def _value(rows, metric: Dict[str, Any]) -> float:
    agg = metric.get("agg", "count")
    if agg == "count":
        return float(len(rows))
    vals = [_f(r.get(metric.get("value"))) for r in rows]
    if agg == "avg":
        return round(sum(vals) / len(vals), 2) if vals else 0.0
    return round(sum(vals), 2)


# ── Grouping ──────────────────────────────────────────────────────────────────

def _bucket(r: Dict[str, Any], dim: str, metric: Dict[str, Any], lang: str) -> str:
    d = r.get(metric["date"])
    if dim == "month":
        return d.strftime("%Y-%m") if d else "—"
    if dim == "quarter":
        return f"{d.year} Q{(d.month - 1) // 3 + 1}" if d else "—"
    if dim == "year":
        return str(d.year) if d else "—"
    if dim == "job_type":
        return _label("job_types", r.get("job_type") or "", lang) if r.get("job_type") else "—"
    if dim == "job":
        return " · ".join(x for x in (r.get("project"), r.get("job_no")) if x) or "—"   # name first, number as metadata
    return str(r.get(dim) or "—")


def _time_buckets(dim: str, start: date, end: date) -> List[str]:
    """Every month / quarter / year in the window, so a chart has no gaps."""
    out, d = [], start.replace(day=1)
    while d <= end:
        key = (d.strftime("%Y-%m") if dim == "month" else f"{d.year} Q{(d.month - 1) // 3 + 1}" if dim == "quarter"
               else str(d.year))
        if key not in out:
            out.append(key)
        d = _add_months(d, 1)
    return out


def _groups(rows, spec: ReportSpec, metric, start, end, lang) -> List[Dict[str, Any]]:
    dim = spec.group_by
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        buckets.setdefault(_bucket(r, dim, metric, lang), []).append(r)
    if dim in ("month", "quarter", "year"):
        if start is None:
            dates = [r.get(metric["date"]) for r in rows if r.get(metric["date"])]
            start, end = (min(dates), max(dates)) if dates else (None, None)
        keys = _time_buckets(dim, start, end) if start else sorted(buckets)
        groups = [{"label": k, "value": _value(buckets.get(k, []), metric)} for k in keys]
    else:
        groups = sorted(({"label": k, "value": _value(v, metric)} for k, v in buckets.items()),
                        key=lambda g: -g["value"])
    # Shares are of the whole period, also for a top N ("前 5 名佔全年 60%"), so they are taken before trimming.
    total = sum(g["value"] for g in groups) or 0.0
    if spec.top_n and dim not in ("month", "quarter", "year"):
        groups = groups[: max(1, spec.top_n)]
    for g in groups:
        g["share"] = round(g["value"] / total * 100, 1) if total else 0.0
    return groups


# ── Lists ─────────────────────────────────────────────────────────────────────

# ── Entry points ──────────────────────────────────────────────────────────────

def plan_report(question: str, history: str = "", today: Optional[date] = None) -> ReportSpec:
    cfg = _cfg()
    prompt = get_prompt(
        "finance.report_spec", question=question, today=(today or date.today()).isoformat(),
        metrics=", ".join(cfg.get("metrics", {})), conditions=", ".join(cfg.get("conditions", {})),
        periods=", ".join(cfg.get("periods", [])), dimensions=", ".join(cfg.get("dimensions", [])),
        conversation_history=history or "(none)")
    return invoke_llm(prompt, ReportSpec, llm_model=report_model())


_TOP = {"english": "Top {n}", "traditional_chinese": "前 {n} 名", "simplified_chinese": "前 {n} 名"}

# ── Money still owed: due dates ───────────────────────────────────────────────
OWED_METRICS = ("owed", "unpaid_payable")


def _due(r: Dict[str, Any]) -> Optional[date]:
    return r.get("due_date") or r.get("date_issued") or r.get("date")


def _by_due(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Oldest due date first — the money most worth chasing at the top."""
    return sorted(rows, key=lambda r: _due(r) or date.max)


def _days_late(r: Dict[str, Any], today: date) -> int:
    d = _due(r)
    return max(0, (today - d).days) if d else 0


def _plain(value: float) -> str:
    return money(value, "").strip()


def compute(spec: ReportSpec, lang: str = "english", today: Optional[date] = None) -> Dict[str, Any]:
    """Every number for the report, plus the optional UI block."""
    cfg = _cfg()
    today = today or date.today()
    metrics = cfg.get("metrics", {})
    if spec.metric not in metrics:
        spec.metric = "revenue"
    # A condition only exists on one kind of record: count that kind.
    by_condition = {"revised": "quotations", "accepted": "quotations", "unpaid": "owed", "overdue": "owed",
                    "staged_payment": "jobs", "in_progress": "jobs", "open": "jobs", "completed": "jobs_completed"}
    own = metrics.get(spec.metric, {})
    keeps = own.get("source") == "payables" and spec.condition in ("unpaid", "overdue")
    want = None if keeps or "formula" in own else by_condition.get(spec.condition or "")
    if want and own.get("source") != metrics[want]["source"]:
        spec.metric = want
    if "formula" in metrics[spec.metric]:
        spec.condition, spec.list = None, False
    metric = metrics[spec.metric]
    if spec.group_by and spec.group_by not in cfg.get("dimensions", []):
        spec.group_by = None
    if not spec.period:   # the question named no period: defaults from the YAML
        d = cfg.get("defaults", {})
        if metric.get("default_period"):
            spec.period = metric["default_period"]
        elif spec.condition in ("staged_payment", "revised", "in_progress", "unpaid", "overdue", "open"):
            spec.period = d.get("condition_period", "all")
        elif spec.group_by or spec.top_n:
            spec.period = d.get("grouped_period", "this_year")
        else:
            spec.period = d.get("period", "this_month")
    if spec.top_n and not spec.group_by:
        spec.group_by = "client"

    facts = load_facts(today)
    start, end, pid = resolve_period(spec, today)
    # Up to today for periods still running (Dec 1–13, not Dec 1–31), so comparisons are like-for-like.
    if start is not None and metric.get("date") != "due_date" and end > today >= start:
        end = today
    metric, rows = _metric_rows(facts, spec, spec.metric, start, end)
    source = metric["source"]
    value = _value(rows, metric)
    fmt = metric.get("format", "count")

    compare = None
    if spec.compare != "none" and start is not None:
        ps, pe = _previous(start, end, spec.compare)
        prev = _value(_metric_rows(facts, spec, spec.metric, ps, pe)[1], metric)
        delta = round((value - prev) / prev * 100, 1) if prev else None
        compare = {"label": _period_text(ps, pe, "custom", lang), "start": ps.isoformat(), "end": pe.isoformat(),
                   "value": prev, "text": _fmt(prev, fmt), "delta_pct": delta,
                   "direction": "up" if value > prev else "down" if value < prev else "flat"}

    groups = _groups(rows, spec, metric, start, end, lang) if spec.group_by else []
    all_groups = (_groups(rows, spec.model_copy(update={"top_n": None}), metric, start, end, lang)
                  if spec.group_by else [])
    limits = cfg.get("limits", {})
    # A count of things also shows the things (up to max_rows) — "本月完成多少工程" lists them below.
    if not spec.group_by and metric.get("agg") == "count" and 0 < len(rows) <= limits.get("max_rows", 50):
        spec.list = True

    # A condition names the list better than the metric ("分期付款工程", not "新增工程").
    title = (_label("conditions", spec.condition, lang) if spec.condition in (cfg.get("labels", {}).get("conditions") or {})
             else _label("metrics", spec.metric, lang))
    period_text = _period_text(start, end, pid, lang)
    result = {
        "metric": spec.metric, "metric_label": title, "format": fmt,
        "period": period_text, "start": start.isoformat() if start else None, "end": end.isoformat() if end else None,
        # A profit figure spans invoices and vendor bills: its count is the jobs involved.
        "value": value, "value_text": _fmt(value, fmt), "compare": compare,
        "count": len({r.get("job_no") for r in rows if r.get("job_no")}) if source == "formula" else len(rows),
        "groups": [{**g, "text": _fmt(g["value"], fmt)} for g in groups],
        "filters": spec.filters.model_dump(exclude_none=True), "condition": spec.condition, "lang": lang,
        "voice": spec.voice,   # read by the LLM with the spec (finance.report_spec), never by pattern-matching
    }

    # What was counted, for the card footer ("來自 86 張發票、41 張供應商單").
    source_word = {"invoices": "invoices", "payables": "bills", "receipts": "receipts",
                   "vendor_payments": "payments", "quotations": "quotations", "jobs": "jobs"}
    sources: Dict[str, int] = {}
    if source == "formula":
        for part_id in metrics[spec.metric]["formula"]:
            m, part_rows = _metric_rows(facts, spec, part_id, start, end)
            key = source_word.get(m["source"], m["source"])
            sources[key] = sources.get(key, 0) + len(part_rows)
    else:
        sources[source_word.get(source, source)] = len(rows)

    spec_dict = spec.model_dump(exclude_none=True)
    spec_dict["filters"] = spec.filters.model_dump(exclude_none=True)
    ctx = {"spec": spec, "spec_dict": spec_dict, "lang": lang, "today": today, "facts": facts,
           "metric": metric, "metric_cfg": metrics[spec.metric], "rows": rows, "value": value, "fmt": fmt,
           "start": start, "end": end, "pid": pid, "period_text": period_text, "title": title,
           "groups": groups, "all_groups": all_groups, "source": source, "currency": cfg.get("currency", "MOP"),
           "good": metrics[spec.metric].get("good", "neutral"), "count": result["count"],
           "record_count": len(rows), "sources": sources}
    card = report_cards.build(ctx, sys.modules[__name__])
    result["block"] = card
    if card:
        result["card"] = {"type": card["type"], "variant": card.get("variant"), "title": card["title"],
                          "period": period_text}
        result["highlight"] = card.get("highlight")
        # Which Insight Agent lens explains this card (insights.select) — the app asks
        # POST /agent/report-insight only when there is one. No LLM here.
        from finance_agent.insight import lens_for
        card["insight_lens"] = lens_for(card.get("spec") or spec_dict)
    return result


def answer(question: str, result: Dict[str, Any], language_instruction: str) -> str:
    """1–2 sentences from the computed facts only."""
    if result.get("card"):
        # The card shows every number: the sentence only states the highlight Python picked.
        # The sentence states exactly the highlight Python picked (cards.sentences) — no LLM.
        text = report_cards.sentence(result["block"], result["lang"], result.get("voice") == "cantonese")
        if text:
            return text
        facts: Dict[str, Any] = {"card": result["card"], "highlight": result.get("highlight")}
        return _phrase(question, facts, language_instruction, result)
    facts = {k: v for k, v in result.items() if k not in ("block", "groups", "rows")}
    if result.get("groups"):
        facts["groups_top"] = [{"label": g["label"], "value": g["text"], "share_pct": g["share"]}
                               for g in result["groups"][:5]]
        facts["groups_count"] = len(result["groups"])
    if result.get("rows"):
        facts["rows"] = result["rows"][:10]
    return _phrase(question, facts, language_instruction, result)


def _phrase(question: str, facts: Dict[str, Any], language_instruction: str, result: Dict[str, Any]) -> str:
    class _Answer(BaseModel):
        text: str = Field(description="The answer, 1–2 sentences.")
    try:
        return invoke_llm(get_prompt("finance.report_answer", question=question,
                                     facts=json.dumps(facts, ensure_ascii=False, default=str),
                                     language_instruction=language_instruction),
                          _Answer, llm_model=report_model()).text.strip()
    except Exception:
        logger.warning("[report] answer phrasing failed", exc_info=True)
        compare = result.get("compare")
        tail = f" ({compare['label']}: {compare['text']})" if compare else ""
        return f"{result['metric_label']} · {result['period']}: {result['value_text']}{tail}"
