"""A job's stage on the 工作 tab: derived from its records, never stored.

One function (`derive_stage`) used by the jobs page (api/services/jobs_page_service.py)
and the report engine, so the page, its counts and Omni's reports never disagree.
Rules, labels and the follow-up threshold: omni-staged.yaml -> jobs_page.

Input records are the report engine's facts (report_engine.load_facts): quotations and
invoices carry `job_no`; invoices carry `balance`, `due_date`, `overdue` (drafts never overdue).
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from util_services.prompt_registry import jobs_page_config

OPEN_STAGES = ("to_quote", "to_sign", "awaiting_signature", "in_progress", "to_invoice", "to_collect")
_CENT = 0.005


def follow_up_days() -> int:
    return int(jobs_page_config().get("follow_up_days", 7))


def _latest_quotation(quotes: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The client-facing quotation in play: the most recently created one."""
    if not quotes:
        return None
    return max(quotes, key=lambda q: (q.get("date_created") or date.min, q.get("number") or ""))


def derive_stage(job: Dict[str, Any], quotes: List[Dict[str, Any]], invoices: List[Dict[str, Any]],
                 today: date, bills: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Stage of one job, first matching rule wins (see the YAML comment above jobs_page).

    Returns {stage, overdue, days, since, needs_follow_up, tone, amount, amount_is_draft, detail, detail_args}:
    `days` = days in the stage (or days overdue), `detail` = a jobs_page.details key.
    """
    status = (job.get("status") or "NEW").upper()
    done = status in ("COMPLETED", "CANCELLED")
    quoted = round(sum(q.get("total") or 0.0 for q in quotes), 2)
    invoiced = round(sum(i.get("total") or 0.0 for i in invoices), 2)
    balance = round(sum(max(i.get("balance") or 0.0, 0.0) for i in invoices), 2)
    latest = _latest_quotation(quotes)
    q_status = (latest or {}).get("status", "")
    overdue = [i for i in invoices if i.get("overdue")]
    created = job.get("date_created")
    out: Dict[str, Any] = {"overdue": False, "days": None, "since": None, "detail": None, "detail_args": {},
                           "amount": quoted or None, "amount_is_draft": False,
                           "quo_no": (latest or {}).get("number")}

    def days_since(d: Optional[date]) -> Optional[int]:
        return max(0, (today - d).days) if d else None

    if status == "CANCELLED" or (done and invoiced >= quoted - _CENT and balance <= _CENT):
        completed = job.get("date_completed")
        out.update(stage="closed", since=completed, amount=invoiced or quoted or None)
        if completed:
            out.update(detail="completed_on", detail_args={"date": completed})
    elif overdue:
        oldest = min(overdue, key=lambda i: i["due_date"])
        n = days_since(oldest["due_date"])
        out.update(stage="to_collect", overdue=True, days=n, since=oldest["due_date"], amount=balance or None,
                   detail="overdue", detail_args={"n": n})
    elif done and invoiced < quoted - _CENT:
        since = job.get("date_completed")
        n = days_since(since)
        out.update(stage="to_invoice", days=n, since=since, amount=round(quoted - invoiced, 2))
        if n is not None:
            out.update(detail="completed_ago", detail_args={"n": n})
    elif done:
        unpaid = [i for i in invoices if (i.get("balance") or 0) > _CENT]
        due = min((i["due_date"] for i in unpaid if i.get("due_date")), default=None)
        out.update(stage="to_collect", since=due, amount=balance or None)
        if due:
            out.update(detail="due_on", detail_args={"date": due})
    elif q_status == "ACCEPTED":
        deadline = job.get("due_date")
        out.update(stage="in_progress", since=deadline)
        if deadline and deadline < today:
            out.update(detail="late", detail_args={"n": (today - deadline).days})
        elif deadline:
            out.update(detail="deadline", detail_args={"date": deadline})
    elif latest and latest.get("signed"):
        # We signed it; waiting for the client to sign it back (「客戶已簽回」 moves it on).
        since = latest.get("date_issued") or latest.get("date_created") or created
        n = days_since(since)
        out.update(stage="awaiting_signature", days=n, since=since, detail="sent_ago", detail_args={"n": n})
    elif latest:
        # A quotation exists but we haven't signed it yet.
        since = latest.get("date_created") or created
        n = days_since(since)
        out.update(stage="to_sign", days=n, since=since, amount_is_draft=q_status == "CREATED")
        if n is not None:
            out.update(detail="created_ago", detail_args={"n": n})
    else:
        n = days_since(created)
        out.update(stage="to_quote", days=n, since=created, amount=None)
        if n is not None:
            out.update(detail="opened_ago", detail_args={"n": n})

    threshold = follow_up_days()
    stage = out["stage"]
    own_follow_up = bool(
        (stage in ("to_quote", "to_sign", "awaiting_signature") and (out["days"] or 0) > threshold)
        or stage == "to_invoice"
        or out["overdue"]
    )
    # A vendor bill past its payment deadline also needs following up — on any job, closed ones
    # too. It is its own reason (shown on its own line), so it doesn't recolour the stage.
    late_bills = [b for b in (bills or []) if b.get("overdue") and b.get("due_date")]
    out["vendor_overdue_days"] = max((today - b["due_date"]).days for b in late_bills) if late_bills else None
    out["needs_follow_up"] = own_follow_up or bool(late_bills)
    # Work still going after the delivery deadline (交期) — past a date, so it counts as 已逾期.
    out["past_deadline"] = stage == "in_progress" and out["detail"] == "late"
    if stage == "closed":
        out["tone"] = None
    elif out["overdue"] or out["past_deadline"]:
        out["tone"] = "critical"
    elif own_follow_up:
        out["tone"] = "caution"
    elif stage == "in_progress":
        out["tone"] = "info"
    else:
        out["tone"] = "neutral"
    return out


def stages_for(facts: Dict[str, Any], today: date) -> Dict[str, Dict[str, Any]]:
    """derive_stage for every job in the report engine's facts, keyed by job number."""
    quotes: Dict[str, List[Dict[str, Any]]] = {}
    for q in facts.get("quotations", []):
        quotes.setdefault(q.get("job_no") or "", []).append(q)
    invoices: Dict[str, List[Dict[str, Any]]] = {}
    for i in facts.get("invoices", []):
        invoices.setdefault(i.get("job_no") or "", []).append(i)
    bills: Dict[str, List[Dict[str, Any]]] = {}
    for b in facts.get("payables", []):
        bills.setdefault(b.get("job_no") or "", []).append(b)
    return {j["number"]: derive_stage(j, quotes.get(j["number"], []), invoices.get(j["number"], []), today,
                                      bills.get(j["number"], []))
            for j in facts.get("jobs", []) if j.get("number")}
