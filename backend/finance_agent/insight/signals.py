"""Signals: the facts a coach looks at for one kind of report, computed in Python.

A lens function gets a View (the card the user is looking at, plus a way to work out related figures
with the same filters) and returns (signals, actions, breakdowns):

  - a Signal is one fact, already formatted the way the app writes it ("50.7%", "MOP $78,200", "222 日"),
    with an English `about` line. agent.apply_tones gives it a tone and a plain `reading` (what it means,
    from insights.lenses.<lens>.readings) so the LLM phrases a meaning Python decided instead of
    interpreting a bare number. The coach may quote ONLY these numbers.
  - an Action is a chip the app can run, built here so it always works (same shape as a card action):
    `spec` reruns the report engine, `mode: arm` fills the input box.
  - a Breakdown is a calculation table ("how is this worked out?"): rows of label · calculation · amount,
    every number from the engine. The coach can attach one; the app draws it.

Comparisons are always like with like: an invoice's age since it was issued next to how many days after
an invoice the client usually pays — never "days overdue" next to "days to pay".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

from finance_agent.services import report_cards as cards
from util_services.prompt_registry import insights_config


@dataclass
class Signal:
    id: str
    value: Optional[float]           # what the thresholds compare (a %, days, an amount, a count)
    text: str                        # how it may be quoted
    about: str                       # what it measures (English, for the LLM)
    name: Optional[str] = None       # the client / vendor / project it is about, as the app names it
    extra: Dict[str, Any] = field(default_factory=dict)   # more quotable facts ({"amount": "MOP $9,800"})
    tone: str = "neutral"            # set by agent.apply_tones
    reading: Optional[str] = None    # what it means, from the YAML readings (agent.apply_tones)
    bands: Optional[str] = None      # the app's rule of thumb for this figure, from the thresholds

    def fact(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"id": self.id, "about": self.about, "value": self.text}
        if self.name:
            out["name"] = self.name
        out.update({k: v for k, v in self.extra.items() if v not in (None, "")})
        if self.reading:
            out["reading"] = self.reading
        if self.bands:
            out["bands"] = self.bands
        out["tone"] = self.tone
        return out


@dataclass
class Action:
    id: str
    payload: Dict[str, Any]          # {label, spec} or {label, mode: "arm", prefill, intent}
    about: str                       # what it does (for the LLM's choice)


@dataclass
class Breakdown:
    id: str
    title: str                       # shown above the table, in the app's language
    rows: List[Dict[str, str]]       # [{label, calc, amount}] — calc may be ""
    about: str                       # what it explains (English, for the LLM)

    def payload(self) -> Dict[str, Any]:
        return {"id": self.id, "title": self.title, "rows": self.rows}


# ── The card being explained, and related figures with the same filters ─────────

class View:
    def __init__(self, spec: Dict[str, Any], block: Dict[str, Any], lang: str, today: date, eng: Any):
        self.spec, self.block, self.lang, self.today, self.eng = spec or {}, block or {}, lang, today, eng
        self.currency = eng._cfg().get("currency", "MOP")
        self.voice = (spec or {}).get("voice") or "written"
        self._facts: Optional[Dict[str, Any]] = None

    # Formats — the same ones the cards and the reply sentence use.
    def money(self, value: float) -> str:
        return f"{self.currency} {cards.cash(value)}"

    def signed(self, value: float) -> str:
        return f"{'+' if value >= 0 else '-'}{self.currency} {cards.cash(abs(value))}"

    def pct(self, value: float) -> str:
        return f"{cards._pct(value)}%"

    def days(self, n: float) -> str:
        n = int(round(n))
        return f"{n} days" if self.lang == "english" else f"{n} 日"

    def word(self, key: str, **kw: Any) -> str:
        """A label from insights.labels in the app's language (written / Cantonese where it differs)."""
        entry = ((insights_config() or {}).get("labels") or {}).get(key) or {}
        text = self._pick(entry) or key
        return text.format(**kw) if kw else text

    def _pick(self, entry: Any) -> str:
        if not isinstance(entry, dict):
            return str(entry or "")
        if self.voice == "cantonese" and self.lang == "traditional_chinese" and entry.get("cantonese"):
            return entry["cantonese"]
        return entry.get(self.lang) or entry.get("english") or ""

    # Related figures.
    @property
    def facts(self) -> Dict[str, Any]:
        if self._facts is None:
            self._facts = self.eng.load_facts(self.today)
        return self._facts

    def _spec(self, **over: Any) -> Any:
        fields = self.eng.ReportSpec.model_fields
        base = {k: v for k, v in self.spec.items() if k in fields}
        base.update(over)
        return self.eng.ReportSpec(**base)

    def card(self, **over: Any) -> Dict[str, Any]:
        """A related card (same filters; same period unless overridden), exactly as the app would draw it."""
        return self.eng.compute(self._spec(**over), self.lang, self.today).get("block") or {}

    def total(self, metric: str, **over: Any) -> float:
        spec = self._spec(metric=metric, group_by=None, top_n=None, list=False, condition=None, compare="none", **over)
        return float(self.eng.compute(spec, self.lang, self.today)["value"])

    def period_over(self) -> Dict[str, Any]:
        return {"period": self.spec.get("period"), "start": self.spec.get("start"), "end": self.spec.get("end")}

    def open_rows(self, metric: str) -> List[Tuple[int, float, Dict[str, Any]]]:
        """Unpaid records of owed / unpaid_payable (all time, same filters): (days late, balance, record)."""
        spec = self._spec(metric=metric, period="all", start=None, end=None, group_by=None, top_n=None,
                          list=False, condition=None)
        _, rows = self.eng._metric_rows(self.facts, spec, metric, None, None)
        out = []
        for r in rows:
            bal = self.eng._f(r.get("balance"))
            if bal > 0.005:
                out.append((self.eng._days_late(r, self.today), bal, r))
        return out

    # Chips, from insights.actions (labels per language and register).
    def action(self, kind: str, key: str, about: str, spec: Optional[Dict[str, Any]] = None,
               **fill: Any) -> Optional[Action]:
        cfg = ((insights_config() or {}).get("actions") or {}).get(kind) or {}
        label = self._pick(cfg.get("label"))
        if not label:
            return None
        fill.setdefault("short", short_name(fill.get("name") or ""))
        payload: Dict[str, Any] = {"label": label.format(**fill)}
        if cfg.get("mode") == "arm":
            payload["mode"] = "arm"
            payload["prefill"] = self._pick(cfg.get("prefill")).format(**fill)
            if cfg.get("intent"):
                payload["intent"] = cfg["intent"]
        else:
            payload["spec"] = spec if spec is not None else dict(cfg.get("spec") or {})
        return Action(id=f"{kind}:{key}" if key else kind, payload=payload, about=about)


_SUFFIX = re.compile(r"(（澳門）|\(澳門\)|\(Macau\))?\s*(工程)?(有限公司|管理機關|管理委員會|Limited|Ltd\.?|Co\.?)$")


def short_name(name: str) -> str:
    """A chip-sized name: 建昇工程有限公司 -> 建昇, 華寶花園管理機關 -> 華寶花園, 安峰（澳門）工程有限公司 -> 安峰."""
    s = _SUFFIX.sub("", (name or "").strip()).strip()
    s = s.split("-")[0] if len(s) > 8 and "-" in s else s      # 利添大廈-公共部份樓宇檢測 -> 利添大廈
    return s or name


def _dedupe(actions: List[Optional[Action]]) -> List[Action]:
    seen, out = set(), []
    for a in actions:
        if a and a.id not in seen:
            seen.add(a.id)
            out.append(a)
    return out


def _change_of(row: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    """(change vs the earlier window, earlier amount) for a breakdown row with a `delta`; new rows: all of it."""
    d = row.get("delta") or {}
    if not d:
        return None, None
    if d.get("basis") == "new":
        return float(row.get("value") or 0), 0.0
    prev = d.get("previous")
    if prev is None:
        return None, None
    return float(row.get("value") or 0) - float(prev), float(prev)


def _median(values: List[int]) -> Optional[int]:
    if not values:
        return None
    v = sorted(values)
    mid = len(v) // 2
    return int(round(v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2))


# ── Owner's own history (the same clock on both sides) ──────────────────────────

def client_history(v: View, client: str) -> Dict[str, Any]:
    """How this client has paid before: fully paid invoices, the usual days from invoice date to last
    receipt, and how many of those were paid after the due date."""
    last: Dict[str, date] = {}
    for r in v.facts.get("receipts") or []:
        if r.get("inv_no") and r.get("date"):
            last[r["inv_no"]] = max(last.get(r["inv_no"], r["date"]), r["date"])
    paid = [i for i in v.facts.get("invoices") or []
            if i.get("client") == client and i.get("status") != "CREATED" and i.get("date_issued")
            and v.eng._f(i.get("balance")) <= 0.005 and i.get("number") in last]
    days = [(last[i["number"]] - i["date_issued"]).days for i in paid]
    late = sum(1 for i in paid if i.get("due_date") and last[i["number"]] > i["due_date"])
    out: Dict[str, Any] = {"paid_invoices_before": len(paid)}
    if days:
        out["usually_paid_days_after_invoice"] = v.days(_median(days))
        out["paid_after_due_date_before"] = f"{late} of {len(paid)}"
    return out


def vendor_history(v: View, vendor: str) -> Dict[str, Any]:
    """How WE have paid this vendor before: bills fully paid and our usual days from bill date to payment."""
    last: Dict[str, date] = {}
    for p in v.facts.get("vendor_payments") or []:
        if p.get("number") and p.get("date"):
            last[p["number"]] = max(last.get(p["number"], p["date"]), p["date"])
    paid = [b for b in v.facts.get("payables") or []
            if b.get("vendor") == vendor and b.get("date") and v.eng._f(b.get("balance")) <= 0.005
            and b.get("number") in last]
    days = [max(0, (last[b["number"]] - b["date"]).days) for b in paid]
    out: Dict[str, Any] = {"bills_paid_before": len(paid)}
    if days:
        out["we_usually_pay_days_after_bill"] = v.days(_median(days))
    return out


def _age(v: View, d: Optional[date]) -> Optional[str]:
    return v.days((v.today - d).days) if d else None


def _per_job(v: View, metric: str, vendor: str, start: Optional[date], end: Optional[date]) -> Tuple[int, float]:
    """(jobs, amount) for one vendor in a window — so a rise can be read as more jobs or a higher price."""
    spec = v._spec(metric=metric, group_by=None, top_n=None, list=False, condition=None,
                   filters={**(v.spec.get("filters") or {}), "vendor": vendor})
    m, rows = v.eng._metric_rows(v.facts, spec, metric, start, end)
    rows = [r for r in rows if (r.get("vendor") or "") == vendor]
    return len({r.get("job_no") for r in rows if r.get("job_no")}), sum(v.eng._f(r.get(m.get("value"))) for r in rows)


# ── Lenses ────────────────────────────────────────────────────────────────────

Result = Tuple[List[Signal], List[Action], List[Breakdown]]


def receivables(v: View) -> Result:
    """Money clients owe us (客戶欠款 aging card, 未付款發票 list)."""
    rows = v.open_rows("owed")
    total = sum(b for _, b, _ in rows)
    if total <= 0:
        return [], [], []
    clients: Dict[str, Dict[str, Any]] = {}
    for d, b, r in rows:
        c = clients.setdefault(r.get("client") or "—", {"total": 0.0, "overdue": 0.0, "late": 0, "n": 0, "oldest": None})
        c["total"] += b
        c["n"] += 1
        if d > 0:
            c["overdue"] += b
            if d >= c["late"]:
                c["late"], c["oldest"] = d, r
    overdue = [(d, b, r) for d, b, r in rows if d > 0]
    od_total = sum(b for _, b, _ in overdue)
    late_clients = [k for k, c in clients.items() if c["late"]]

    sigs = [Signal("owed_total", total, v.money(total), "money clients owe us now (all unpaid invoices)",
                   extra={"invoices": len(rows), "clients": len(clients)})]
    share = od_total / total * 100
    sigs.append(Signal("overdue_share_pct", share, v.pct(share), "share of that money already past its due date",
                       extra={"overdue_amount": v.money(od_total), "clients_overdue": len(late_clients)}))
    acts: List[Optional[Action]] = []
    if overdue:
        o90 = sum(b for d, b, _ in overdue if d > 90)
        s90 = o90 / total * 100
        sigs.append(Signal("over_90_share_pct", s90, v.pct(s90),
                           "share overdue by more than 90 days — the hardest money to collect",
                           extra={"amount": v.money(o90)}))
        d, b, r = max(overdue, key=lambda x: x[0])
        oldest = r.get("client") or "—"
        sigs.append(Signal("oldest_overdue_days", d, v.days(d), "how far past its due date the single oldest overdue "
                           "invoice is; its age since issue and the client's own history use the same clock",
                           name=oldest, extra={"project": r.get("project"), "amount": v.money(b),
                                               "this_invoice_days_since_issued": _age(v, r.get("date_issued")),
                                               **client_history(v, oldest)}))
        big_name, big = max(((k, c) for k, c in clients.items() if c["overdue"] > 0), key=lambda kv: kv[1]["overdue"])
        if big_name != oldest:
            sigs.append(Signal("biggest_overdue", big["overdue"], v.money(big["overdue"]),
                               "the client with the most money overdue, with their own history", name=big_name,
                               extra={"days_past_due": v.days(big["late"]),
                                      "this_invoice_days_since_issued": _age(v, (big["oldest"] or {}).get("date_issued")),
                                      **client_history(v, big_name)}))
        for name in dict.fromkeys([oldest, big_name]):
            c = clients[name]
            acts.append(v.action("collect", name, f"record a receipt from {name} (fills the input box)",
                                 name=name, amount=cards.plain(c["overdue"])))
            acts.append(v.action("client_invoices", name, f"open {name}'s unpaid invoices", name=name,
                                 spec={"metric": "owed", "condition": None, "list": True, "group_by": None,
                                       "top_n": None, "period": "all", "start": None, "end": None,
                                       "compare": "none", "filters": {"client": name}}))
    top_name, top = max(clients.items(), key=lambda kv: kv[1]["total"])
    ts = top["total"] / total * 100
    sigs.append(Signal("top_debtor_share_pct", ts, v.pct(ts), "the biggest debtor's share of all money owed",
                       name=top_name, extra={"amount": v.money(top["total"]),
                                             "of_which_overdue": v.money(top["overdue"]) if top["overdue"] else "none"}))
    bds: List[Breakdown] = []
    buckets = [(0, 0, "not_due"), (1, 30, "d1_30"), (31, 60, "d31_60"), (61, 90, "d61_90"), (91, 10**6, "d90_plus")]
    age_rows = []
    for lo, hi, key in buckets:
        amt = sum(b for d, b, _ in rows if lo <= max(d, 0) <= hi)
        age_rows.append({"label": v.word(key), "calc": "", "amount": v.money(amt)})
    age_rows.append({"label": v.word("owed_total"), "calc": "", "amount": v.money(total)})
    bds.append(Breakdown("owed_by_age", v.word("bd_owed_by_age"), age_rows,
                         "what clients owe, split by how far past due"))
    start = v.today - timedelta(days=364)
    invoiced = v.total("invoiced", period="custom", start=start.isoformat(), end=v.today.isoformat())
    if invoiced > 0:
        dso = total / invoiced * 365
        sigs.append(Signal("dso_days", dso, v.days(dso),
                           "days of sales outstanding = money owed now ÷ last 365 days' invoicing × 365",
                           extra={"invoiced_last_365_days": v.money(invoiced)}))
        bds.append(Breakdown("dso_calc", v.word("bd_dso"), [
            {"label": v.word("owed_total"), "calc": "", "amount": v.money(total)},
            {"label": v.word("invoiced_365"), "calc": "", "amount": v.money(invoiced)},
            {"label": "DSO", "calc": f"{cards.plain(total)} ÷ {cards.plain(invoiced)} × 365", "amount": v.days(dso)},
        ], "how DSO is worked out"))
    return sigs, _dedupe(acts), bds


def payables(v: View) -> Result:
    """Money we owe vendors (未付供應商 aging card)."""
    rows = v.open_rows("unpaid_payable")
    total = sum(b for _, b, _ in rows)
    if total <= 0:
        return [], [], []
    vendors: Dict[str, Dict[str, Any]] = {}
    for d, b, r in rows:
        x = vendors.setdefault(r.get("vendor") or "—", {"total": 0.0, "overdue": 0.0, "late": 0, "oldest": None})
        x["total"] += b
        if d > 0:
            x["overdue"] += b
            if d >= x["late"]:
                x["late"], x["oldest"] = d, r
    od_total = sum(x["overdue"] for x in vendors.values())
    sigs = [Signal("unpaid_total", total, v.money(total), "vendor bills we have not paid yet",
                   extra={"bills": len(rows), "vendors": len(vendors)}),
            Signal("overdue_total", od_total, v.money(od_total), "of which past the due date (late payments to vendors)",
                   extra={"vendors_overdue": sum(1 for x in vendors.values() if x["late"])})]
    acts: List[Optional[Action]] = []
    late = sorted(((k, x) for k, x in vendors.items() if x["late"]), key=lambda kv: -kv[1]["late"])
    if late:
        name, x = late[0]
        sigs.append(Signal("most_overdue_days", x["late"], v.days(x["late"]), "how far past its due date our most "
                           "overdue vendor bill is; its age since the bill date and how we usually pay this vendor "
                           "use the same clock", name=name,
                           extra={"amount": v.money(x["overdue"]),
                                  "this_bill_days_since_issued": _age(v, (x["oldest"] or {}).get("date")),
                                  **vendor_history(v, name)}))
        for name, x in late[:2]:
            acts.append(v.action("pay", name, f"record a payment to {name} (fills the input box)", name=name,
                                 amount=cards.plain(x["overdue"])))
        acts.append(v.action("vendor_bills", late[0][0], f"open {late[0][0]}'s unpaid bills", name=late[0][0],
                             spec={"metric": "unpaid_payable", "condition": None, "list": True, "group_by": None,
                                   "top_n": None, "period": "all", "start": None, "end": None, "compare": "none",
                                   "filters": {"vendor": late[0][0]}}))
    soon = [(d, b, r) for d, b, r in rows if d <= 0 and (v.eng._due(r) or v.today) <= v.today + timedelta(days=14)]
    if soon:
        amt = sum(b for _, b, _ in soon)
        sigs.append(Signal("due_next_14_days", amt, v.money(amt), "vendor bills falling due in the next 14 days",
                           extra={"bills": len(soon)}))
    owed = v.total("owed", period="all", start=None, end=None)
    bds: List[Breakdown] = []
    if owed > 0:
        ratio = total / owed * 100
        sigs.append(Signal("clients_owe_us", owed, v.money(owed), "what clients owe us now — money coming in (context)"))
        sigs.append(Signal("vendor_bills_vs_client_debt_pct", ratio, v.pct(ratio),
                           "our unpaid vendor bills as a share of what clients owe us"))
        bds.append(Breakdown("owe_vs_owed", v.word("bd_owe_vs_owed"), [
            {"label": v.word("unpaid_vendors"), "calc": "", "amount": v.money(total)},
            {"label": v.word("of_which_overdue"), "calc": "", "amount": v.money(od_total)},
            {"label": v.word("owed_total"), "calc": "", "amount": v.money(owed)},
            {"label": v.word("ratio"), "calc": f"{cards.plain(total)} ÷ {cards.plain(owed)}", "amount": v.pct(ratio)},
        ], "what we owe vendors next to what clients owe us"))
    return sigs, _dedupe(acts), bds


def vendor_spend(v: View) -> Result:
    """What we pay / owe vendors, by vendor (已付 / 應付 breakdown or total)."""
    spec = v.spec
    metric = spec.get("metric") if spec.get("metric") in ("paid_out", "payable") else "paid_out"
    b = v.block
    if not (b.get("type") == "breakdown" and spec.get("group_by") == "vendor" and not spec.get("top_n")):
        b = v.card(metric=metric, group_by="vendor", top_n=None, list=False, condition=None)
    rows = b.get("rows") or []
    total = sum(float(r.get("value") or 0) for r in rows)
    if total <= 0:
        return [], [], []
    period = (b.get("period") or {}).get("label")
    sigs = [Signal("spend_total", total, v.money(total), f"total {('paid to' if metric == 'paid_out' else 'billed by')} "
                   f"vendors in the period", extra={"period": period, "vendors": len(rows)})]
    d = b.get("delta") or {}
    if d.get("pct") is not None and not d.get("basis"):
        sigs.append(Signal("change_pct", d["pct"], v.pct(abs(d["pct"])), "change of that total vs the earlier window",
                           extra={"direction": d.get("direction"), "vs": d.get("vs"),
                                  "before": v.money(d["previous"]) if d.get("previous") is not None else None}))
    bds: List[Breakdown] = []
    ratio = b.get("ratio") or {}
    if ratio.get("pct") is not None:
        base_metric = "revenue" if metric == "paid_out" else "invoiced"
        base = v.total(base_metric, **v.period_over())
        sigs.append(Signal("share_of_income_pct", ratio["pct"], ratio.get("text") or v.pct(ratio["pct"]),
                           f"vendor cost as a share of {'money received' if metric == 'paid_out' else 'invoiced'} in "
                           f"the same period — how much of each fee goes out to subcontractors",
                           extra={"label": ratio.get("label"), "income": v.money(base)}))
        if base > 0:
            bds.append(Breakdown("share_of_income", v.word("bd_share_of_income"), [
                {"label": v.word("paid_out" if metric == "paid_out" else "payable"), "calc": "", "amount": v.money(total)},
                {"label": v.word("revenue" if metric == "paid_out" else "invoiced"), "calc": "", "amount": v.money(base)},
                {"label": v.word("share"), "calc": f"{cards.plain(total)} ÷ {cards.plain(base)}",
                 "amount": ratio.get("text") or v.pct(ratio["pct"])},
            ], "how the share of income is worked out"))
    top = rows[0]
    sigs.append(Signal("top_vendor_share_pct", top.get("share"), v.pct(top.get("share") or 0),
                       "the biggest vendor's share of this spend", name=top.get("title"),
                       extra={"amount": v.money(top.get("value") or 0), "jobs": top.get("note")}))
    moves = [(r, *_change_of(r)) for r in rows]
    moves = [(r, c, p) for r, c, p in moves if c]
    acts: List[Optional[Action]] = []
    rise = max((m for m in moves if m[1] > 0), key=lambda m: m[1], default=None)
    drop = min((m for m in moves if m[1] < 0), key=lambda m: m[1], default=None)
    for sid, m, what in (("biggest_rise", rise, "the vendor whose spend rose most"),
                         ("biggest_drop", drop, "the vendor whose spend fell most")):
        if not m:
            continue
        r, c, prev = m
        delta = r.get("delta") or {}
        extra = {"now": v.money(r.get("value") or 0),
                 "before": "none — new this period" if delta.get("basis") == "new" else v.money(prev or 0),
                 "jobs": r.get("note")}
        if sid == "biggest_rise":
            per, bd = _price_per_job(v, b, metric, r.get("title") or "")
            extra.update(per)
            if bd:
                bds.append(bd)
        sigs.append(Signal(sid, c, f"{'+' if c > 0 else '-'}{cards.cash(abs(c))}", what, name=r.get("title"), extra=extra))
    for r in [x for x in (rise[0] if rise else None, top) if x]:
        acts.append(v.action("vendor_records", r.get("title") or "", f"open {r.get('title')}'s records in this period",
                             name=r.get("title") or "",
                             spec={"list": True, "group_by": None, "top_n": None, "filters": {"vendor": r.get("title")}}))
    acts.append(v.action("by_month", "", "see the spend month by month",
                         spec={"group_by": "month", "top_n": None, "list": False}))
    return sigs, _dedupe(acts), bds


def _price_per_job(v: View, b: Dict[str, Any], metric: str, vendor: str) -> Tuple[Dict[str, Any], Optional[Breakdown]]:
    """The riser's jobs and average per job, this window vs the earlier one: more work, or a higher price?"""
    period = b.get("period") or {}
    if not (period.get("start") and period.get("end")):
        return {}, None
    start, end = date.fromisoformat(period["start"]), date.fromisoformat(period["end"])
    mode = cards._compare_mode(cards._type_cfg("breakdown"), v._spec(), period.get("id") or "")
    if mode == "none":
        return {}, None
    ps, pe = v.eng._previous(start, end, mode)
    jobs_now, amt_now = _per_job(v, metric, vendor, start, end)
    jobs_before, amt_before = _per_job(v, metric, vendor, ps, pe)
    out: Dict[str, Any] = {"jobs_before": jobs_before}
    rows = [{"label": v.word("now"), "calc": v.word("jobs_n", n=jobs_now), "amount": v.money(amt_now)}]
    if jobs_now:
        out["per_job_now"] = v.money(amt_now / jobs_now)
        rows.append({"label": v.word("per_job_now"), "calc": f"{cards.plain(amt_now)} ÷ {jobs_now}",
                     "amount": v.money(amt_now / jobs_now)})
    rows.append({"label": v.word("before"), "calc": v.word("jobs_n", n=jobs_before), "amount": v.money(amt_before)})
    if jobs_before:
        out["per_job_before"] = v.money(amt_before / jobs_before)
        rows.append({"label": v.word("per_job_before"), "calc": f"{cards.plain(amt_before)} ÷ {jobs_before}",
                     "amount": v.money(amt_before / jobs_before)})
    return out, Breakdown("riser_per_job", v.word("bd_riser_per_job", name=short_name(vendor)), rows,
                          f"{vendor}: jobs and price per job, this period vs the earlier one")


def _loss_jobs(v: View, over: Dict[str, Any]) -> Tuple[Optional[Signal], Optional[Dict[str, Any]]]:
    """Jobs whose vendor bills exceed what was invoiced (theoretical profit < 0) in the period."""
    jb = v.card(metric="gross_profit", group_by="job", top_n=None, list=False, condition=None, compare="none", **over)
    rows = jb.get("rows") or []
    losses = sorted((r for r in rows if float(r.get("value") or 0) < 0), key=lambda r: float(r.get("value") or 0))
    if not losses:
        return None, None            # "no loss-making jobs" is not worth a sentence
    worst = losses[0]
    sig = Signal("loss_jobs", len(losses), str(len(losses)),
                 "how many jobs had vendor bills larger than what was invoiced in the period (negative theoretical "
                 "profit); worst_job is only the worst ONE of them",
                 extra={"worst_job": worst.get("title"), "worst_amount": v.money(worst.get("value") or 0),
                        "jobs_in_period": len(rows)})
    return sig, worst


def profitability(v: View) -> Result:
    """理論 / 已實現毛利潤 as one figure or a trend."""
    spec, b = v.spec, v.block
    metric = spec.get("metric")
    hero = (b.get("hero") or {}).get("value")
    if hero is None:
        return [], [], []
    period = b.get("period") or {}
    over = v.period_over()
    one_record = bool((spec.get("filters") or {}).get("project") or (spec.get("filters") or {}).get("client"))
    sigs = [Signal("profit", hero, v.money(hero), "the figure on the card",
                   extra={"label": b.get("title"), "period": period.get("label")})]
    ratio = b.get("ratio") or {}
    if ratio.get("pct") is not None:
        sigs.append(Signal("margin_pct", ratio["pct"], ratio.get("text") or v.pct(ratio["pct"]),
                           "gross margin = this profit ÷ invoiced (or received); only vendor costs are subtracted"))
    d = b.get("delta") or {}
    if d.get("pct") is not None and not d.get("basis"):
        sigs.append(Signal("change_pct", d["pct"], v.pct(abs(d["pct"])), "change vs the earlier window",
                           extra={"direction": d.get("direction"), "vs": d.get("vs"),
                                  "before": v.money(d["previous"]) if d.get("previous") is not None else None}))
    # The four parts behind both figures, and the timing gaps between them ("why is it this value?").
    invoiced = v.total("invoiced", **over)
    bills = v.total("payable", **over)
    received = v.total("revenue", **over)
    paid = v.total("paid_out", **over)
    theo, real = invoiced - bills, received - paid
    bds = [Breakdown("paper_vs_cash", v.word("bd_paper_vs_cash"), [
        {"label": v.word("invoiced"), "calc": "", "amount": v.money(invoiced)},
        {"label": v.word("payable"), "calc": "", "amount": v.money(bills)},
        {"label": v.word("gross_profit"), "calc": f"{cards.plain(invoiced)} − {cards.plain(bills)}", "amount": v.money(theo)},
        {"label": v.word("revenue"), "calc": "", "amount": v.money(received)},
        {"label": v.word("paid_out"), "calc": "", "amount": v.money(paid)},
        {"label": v.word("realized_profit"), "calc": f"{cards.plain(received)} − {cards.plain(paid)}", "amount": v.money(real)},
    ], "how theoretical (on paper) and realised (in cash) gross profit are worked out, from the same period")]
    sigs.append(Signal("received_minus_invoiced", received - invoiced, v.signed(received - invoiced),
                       "money received in the period minus invoices issued in the period: positive = some of it paid "
                       "older invoices; negative = some of this period's invoices are not paid yet",
                       extra={"amount": v.money(abs(received - invoiced)), "received": v.money(received),
                              "invoiced": v.money(invoiced)}))
    if abs(paid - bills) >= 1:
        sigs.append(Signal("paid_minus_bills", paid - bills, v.signed(paid - bills),
                           "paid to vendors in the period minus vendor bills of the period: positive = older bills paid",
                           extra={"amount": v.money(abs(paid - bills)), "paid": v.money(paid), "bills": v.money(bills)}))
    if theo > 0:
        cc = real / theo * 100
        if one_record or cc < 90:
            sigs.append(Signal("collected_share_of_paper_profit", cc, v.pct(cc),
                               "realised ÷ theoretical gross profit: how much of the profit on paper has become cash",
                               extra={"theoretical": v.money(theo), "realised": v.money(real)}))
    if d.get("previous") is not None and not d.get("basis"):
        bds.append(Breakdown("vs_last_year", v.word("bd_vs_earlier", vs=d.get("vs") or ""), [
            {"label": period.get("label") or v.word("now"), "calc": "", "amount": v.money(hero)},
            {"label": d.get("vs") or v.word("before"), "calc": "", "amount": v.money(d["previous"])},
            {"label": v.word("change"), "calc": f"({cards.plain(hero)} − {cards.plain(d['previous'])}) ÷ "
                                                f"{cards.plain(d['previous'])}", "amount": f"{d['pct']:+.1f}%"},
        ], "this period against the same days of the earlier one"))
    acts: List[Optional[Action]] = []
    late = [(d_, bal, r) for d_, bal, r in v.open_rows("owed") if d_ > 0]
    if late:
        od = sum(bal for _, bal, _ in late)
        per: Dict[str, float] = {}
        for _, bal, r in late:
            per[r.get("client") or "—"] = per.get(r.get("client") or "—", 0.0) + bal
        name = max(per, key=per.get)
        days = max(d_ for d_, _, r in late if (r.get("client") or "—") == name)
        sigs.append(Signal("overdue_client_money", od, v.money(od),
                           "client money for these jobs that is past due now (any period) — profit not yet in the bank",
                           name=name, extra={"client_overdue": v.money(per[name]), "days_past_due": v.days(days)}))
        acts.append(v.action("collect", name, f"record a receipt from {name} (fills the input box)", name=name,
                             amount=cards.plain(per[name])))
    loss, worst = _loss_jobs(v, over)
    if loss:
        sigs.append(loss)
    if worst:
        acts.append(v.action("project", worst.get("title") or "", f"open {worst.get('title')} on its own",
                             name=worst.get("title") or "",
                             spec={"group_by": None, "top_n": None, "list": False, "metric": "gross_profit",
                                   "filters": {"project": worst.get("title")}}))
    points = (b.get("chart") or {}).get("points") or []
    if points:
        end = period.get("end")
        best = max(points, key=lambda p: p["value"])
        sigs.append(Signal("by_period", None, "; ".join(f"{p['label']} {v.money(p['value'])}" for p in points),
                           "the card's bars, oldest first",
                           extra={"highest": best["label"], "last_bar_still_running": bool(end and end >= v.today.isoformat())}))
    if spec.get("group_by") != "job" and not one_record:
        acts.append(v.action("by_job", "", "see which jobs made the profit",
                             spec={"group_by": "job", "top_n": 5, "list": False}))
    return sigs, _dedupe(acts), bds


def project_mix(v: View) -> Result:
    """Where the profit comes from: by job / client / job type."""
    spec = v.spec
    dim = spec.get("group_by")
    b = v.card(group_by=dim, top_n=None, list=False)
    rows = b.get("rows") or []
    if not rows:
        return [], [], []
    total = sum(float(r.get("value") or 0) for r in rows)
    if total <= 0:
        return [], [], []
    what = {"job": "jobs", "client": "clients", "job_type": "job types"}.get(dim, dim)
    k = spec.get("top_n") or 5
    top_k = sum(float(r.get("value") or 0) for r in rows[:k])
    sigs = [Signal("group_count", len(rows), str(len(rows)), f"{what} with profit in the period",
                   extra={"what": what, "total": v.money(total), "period": (b.get("period") or {}).get("label")}),
            Signal("top_n_share_pct", top_k / total * 100, v.pct(top_k / total * 100),
                   f"share of the period's profit made by the top {k} {what} together", extra={"n": k}),
            Signal("top1_share_pct", rows[0].get("share"), v.pct(rows[0].get("share") or 0),
                   "the biggest single one's share of the period's profit", name=rows[0].get("title"),
                   extra={"amount": v.money(rows[0].get("value") or 0)})]
    acts: List[Optional[Action]] = []
    filter_key = {"job": "project", "client": "client"}.get(dim)
    if filter_key:
        acts.append(v.action("project", rows[0].get("title") or "", f"open {rows[0].get('title')} on its own",
                             name=rows[0].get("title") or "",
                             spec={"group_by": None, "top_n": None, "list": False,
                                   "filters": {filter_key: rows[0].get("title")}}))
    if dim == "job":
        loss, worst = _loss_jobs(v, v.period_over())
        if loss:
            sigs.append(loss)
        if worst:
            acts.append(v.action("project", worst.get("title") or "", f"open {worst.get('title')} on its own",
                                 name=worst.get("title") or "",
                                 spec={"group_by": None, "top_n": None, "list": False, "metric": "gross_profit",
                                       "filters": {"project": worst.get("title")}}))
    return sigs, _dedupe(acts), []


LENSES: Dict[str, Callable[[View], Result]] = {
    "receivables": receivables,
    "payables": payables,
    "vendor_spend": vendor_spend,
    "profitability": profitability,
    "project_mix": project_mix,
}
