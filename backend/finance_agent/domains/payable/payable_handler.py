"""payable:record handler — record what the firm owes / paid a VENDOR for a job.

A consultancy subcontracts quotation items (lift inspection, fire services, drone
survey, lab tests…) to other companies. The user says e.g.
  "大昌升降機 bill 6,000 for 濠庭都會 lift inspection"     -> a vendor bill (應付)
  "已付大昌升降機 6000，支票 512233"                       -> a payment (已付) on that bill
  "付了 3,300 給恒安消防 做 星海豪庭 消防年檢"              -> bill + payment in one go

Message -> PayableRequest (LLM, structured) -> Python finds the job and the bill,
saves, and answers with the job's updated ledger (應收 / 應付 / 理論毛利潤 …).
Nothing is guessed: a missing amount / vendor or an unclear job is asked back.
"""

import logging
import re
from datetime import date
from typing import Any, Dict, List, Literal, Optional

from langgraph.types import interrupt
from pydantic import BaseModel, Field

from api.services import ledger_service
from finance_agent.services import payment_terms
from finance_agent.state.FinanceAgentState import FinanceAgentState
from storage.tinydb_job_store import job_db
from storage.tinydb_payable_store import payable_db
from util_services import language, progress
from util_services.llm_wrapper import invoke_llm
from util_services.prompt_registry import get_prompt

logger = logging.getLogger(__name__)

_JOB_NO = re.compile(r"[A-Z]{2,5}-\d{2}-\d{1,3}(?:-\d+)?", re.I)


class NeedAnswer(Exception):
    """record() can't save yet: `question` goes back to the user (graph interrupt)."""

    def __init__(self, question: str):
        super().__init__(question)
        self.question = question


class PayableRequest(BaseModel):
    action: Literal["bill", "payment", "bill_and_payment", "due_date"] = Field(
        description="bill = the vendor charged us (應付); payment = we paid a vendor bill already recorded or "
                    "being paid now (已付); bill_and_payment = paid a vendor with no bill recorded before; "
                    "due_date = only change WHEN a bill already recorded must be paid (e.g. after Omni stated "
                    "its deadline: 「改為 60 日」, 「1月31日先到期」).")
    job_no: Optional[str] = Field(None, description="A job number exactly as written, e.g. JICP-26-25-1.")
    job_words: Optional[str] = Field(None, description="Place / project / client words naming the job, e.g. 濠庭都會 2026.")
    vendor_name: Optional[str] = Field(None, description="The vendor (subcontractor) company as written.")
    description: Optional[str] = Field(None, description="What the vendor does, e.g. 升降機年度檢測（2部）.")
    amount: Optional[float] = Field(None, description="MOP amount as a number.")
    date: Optional[str] = Field(None, description="YYYY-MM-DD of the bill or payment; empty means today.")
    due_date: Optional[str] = Field(None, description="YYYY-MM-DD the vendor bill must be paid by, if a DATE is said.")
    due_days: Optional[int] = Field(None, description="Days to pay, if said as a count (「60日內」, 「net 45」 -> 60 / 45).")
    method: Optional[Literal["cheque", "transfer", "interbank", "cash"]] = None
    check_number: Optional[str] = None
    bank_name: Optional[str] = None


def _squash(text: Any) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def _find_jobs(req: PayableRequest, user_input: str) -> List[Dict[str, Any]]:
    jobs = job_db.list_all()
    numbers = [req.job_no] if req.job_no else _JOB_NO.findall(user_input)
    for n in numbers:
        hit = [j for j in jobs if _squash(j.get("job_no")) == _squash(n)]
        if hit:
            return hit
    # Users name the building / client and roughly the work ("金城大廈今年嘅樓宇檢測"), with no
    # spaces to split on — so look for each job's own parts inside what they said.
    if not (req.job_words or "").strip():
        return []      # no job named: a payment finds it from the vendor's open bill
    said = _squash(f"{req.job_words} {user_input}")
    scored = [(s, j) for j in jobs if (s := _score(j, said))[0] > 0]
    if not scored:
        return []
    best = max(s for s, _ in scored)
    hits = [j for s, j in scored if s == best]
    # Several matches: prefer the open ones, newest first.
    open_ = [j for j in hits if (j.get("status") or "").upper() not in ("COMPLETED", "CANCELLED")]
    return sorted(open_ or hits, key=lambda j: j.get("date_created") or "", reverse=True)


_CLIENT_SUFFIX = re.compile(r"[（(][^）)]*[）)]|建築工程有限公司|工程有限公司|有限公司|管理機關|管理委員會|業主")


def _score(job: Dict[str, Any], said: str) -> tuple:
    """(anchors, work) for how well `said` names the job. Anchors: the building (title before
    "-"), the client and the whole work title found in it. Work: the length of the work title
    when said in full (so "2026年度公共部份樓宇檢測" beats "公共部份樓宇檢測"), else how many of
    its two-character pieces were said ("樓宇檢測" → 樓宇 · 宇檢 · 檢測). No anchor = no match."""
    title = _squash(job.get("title"))
    building, _, work = title.partition("-")
    client = _CLIENT_SUFFIX.sub("", _squash(job.get("client")))
    anchors = sum(bool(p) and len(p) >= 2 and p in said for p in {building, client, work})
    if not anchors:
        return (0, 0)
    if work and work in said:
        return (anchors, len(work) * 10)
    return (anchors, sum(work[i:i + 2] in said for i in range(len(work) - 1)))


def _narrow(jobs: List[Dict[str, Any]], req: PayableRequest, today: date) -> List[Dict[str, Any]]:
    """Users name the client / building, not the job number, and a building has a job most
    years ("金城大廈 樓宇檢測" = 2026 and 2024). Of several matches keep, in turn, the jobs
    where this vendor has an open bill (a payment settles a bill), then this year's jobs.
    A step that would leave none is skipped; whatever is left over is asked."""
    if len(jobs) > 1 and req.vendor_name and req.action == "payment":
        with_bill = {b.get("job_no") for b in payable_db.bills() if _same_vendor(b.get("vendor_name"), req.vendor_name)
                     and payable_db.bill_status(b)["balance"] > 0.005}
        jobs = [j for j in jobs if j.get("job_no") in with_bill] or jobs
    if len(jobs) > 1:
        year = f"-{today.year % 100:02d}-"
        jobs = [j for j in jobs if year in str(j.get("job_no") or "")] or jobs
    return jobs


def _same_vendor(a: str, b: str) -> bool:
    a, b = _squash(a), _squash(b)
    return bool(a and b) and (a in b or b in a)


def _money(v: float) -> str:
    return f"MOP {v:,.0f}" if float(v).is_integer() else f"MOP {v:,.2f}"


_T = {
    "ask_amount": ("How much was it (MOP)?", "金額是多少（MOP）？", "金额是多少（MOP）？"),
    "ask_vendor": ("Which vendor is it?", "是哪一間供應商？", "是哪一家供应商？"),
    "ask_job": ("Which job is this for? Give the client or project name (e.g. 金城大廈 樓宇檢測).",
                "這是哪個工程的？請提供客戶或項目名稱（例如：金城大廈 樓宇檢測）。",
                "这是哪个工程的？请提供客户或项目名称（例如：金城大厦 楼宇检测）。"),
    "pick_job": ("Several jobs match — which one?", "有幾個工程符合，是哪一個？", "有几个工程符合，是哪一个？"),
    "bill": ("Recorded vendor bill {no}: {vendor}, {amount} for {job}.",
             "已記錄應付 {no}：{vendor} {amount}（{job}）。", "已记录应付 {no}：{vendor} {amount}（{job}）。"),
    "paid": ("Recorded payment of {amount} to {vendor} on {no}{how}.",
             "已記錄付款 {amount} 給 {vendor}（{no}）{how}。", "已记录付款 {amount} 给 {vendor}（{no}）{how}。"),
    "due_set": ("Updated vendor bill {no} ({vendor}, {job}).", "已更新應付 {no}（{vendor}，{job}）。",
                "已更新应付 {no}（{vendor}，{job}）。"),
    "ask_due": ("When should it be paid by (a date, or a number of days)?", "幾時到期？（日期或日數）",
                "什么时候到期？（日期或天数）"),
    "over": ("Note: that is {extra} more than the bill's balance.",
             "注意：比應付餘額多 {extra}。", "注意：比应付余额多 {extra}。"),
    "ledger": ("{job} now: receivable {receivable} · payable {payable} · gross profit {gross_profit} · "
               "received {received} · paid {paid_out} · realised profit {realized_profit}.",
               "{job} 現時：應收 {receivable} · 應付 {payable} · 理論毛利潤 {gross_profit} · 已收 {received} · "
               "已付 {paid_out} · 已實現毛利潤 {realized_profit}。",
               "{job} 现时：应收 {receivable} · 应付 {payable} · 理论毛利润 {gross_profit} · 已收 {received} · "
               "已付 {paid_out} · 已实现毛利润 {realized_profit}。"),
}
_LANGS = ("english", "traditional_chinese", "simplified_chinese")
_METHODS = {"cheque": ("cheque", "支票", "支票"), "transfer": ("transfer", "轉賬", "转账"),
            "interbank": ("interbank transfer", "跨行轉賬", "跨行转账"), "cash": ("cash", "現金", "现金")}


def _t(key: str, lang: str, **kw: Any) -> str:
    text = _T[key][_LANGS.index(lang) if lang in _LANGS else 0]
    return text.format(**kw)


_ASKS = ("ask_amount", "ask_vendor", "ask_job", "pick_job", "ask_due")


def asked_question(reply: str) -> bool:
    """Omni's reply was one of this flow's questions (exact text — Omni wrote it)."""
    first = (reply or "").strip().splitlines()[0] if (reply or "").strip() else ""
    return any(first == text for key in _ASKS for text in _T[key])


def record(req: PayableRequest, user_input: str, lang: str, today: Optional[date] = None) -> str:
    """Validate, save, and return the reply text. Raises NeedAnswer when something is missing or unclear."""
    today = today or date.today()
    jobs = _find_jobs(req, user_input)
    if not jobs and req.action in ("payment", "due_date") and req.vendor_name:
        # "已付恒安消防 3300" names no job: the vendor's open bill says which one.
        open_bills = [b for b in payable_db.bills() if _same_vendor(b.get("vendor_name"), req.vendor_name)
                      and payable_db.bill_status(b)["balance"] > 0.005]
        if req.amount and len(open_bills) > 1:
            exact = [b for b in open_bills if abs(payable_db.bill_status(b)["balance"] - req.amount) < 0.005]
            open_bills = exact or open_bills
        job_nos = {b.get("job_no") for b in open_bills}
        jobs = [j for j in job_db.list_all() if j.get("job_no") in job_nos]
    if not jobs and req.action == "due_date":
        # 「改為 60 日」 right after Omni stated a bill's deadline: the latest bill (of that vendor, if named).
        recent = [b for b in payable_db.bills() if not req.vendor_name or _same_vendor(b.get("vendor_name"), req.vendor_name)]
        if recent:
            latest = max(recent, key=lambda b: str(b.get("date_created") or ""))
            jobs = [j for j in job_db.list_all() if j.get("job_no") == latest.get("job_no")]
    if not jobs:
        raise NeedAnswer(_t("ask_job", lang))
    jobs = _narrow(jobs, req, today)
    if len(jobs) > 1:
        options = "\n".join(f"• {j.get('title')} · {j.get('job_no')}" if j.get("title") else f"• {j.get('job_no')}"
                            for j in jobs[:5])
        raise NeedAnswer(f"{_t('pick_job', lang)}\n{options}")
    job = jobs[0]
    job_no = job.get("job_no")
    job_label = f"{job.get('title')} · {job_no}" if job.get("title") else job_no   # name first, number as metadata
    when = req.date or today.isoformat()

    bills = payable_db.bills(job_no)
    open_bills = [b for b in bills if payable_db.bill_status(b)["balance"] > 0.005]
    target = None
    if req.action == "due_date":
        return _change_due(req, job_label, open_bills or bills, lang)
    if req.action == "payment":
        candidates = [b for b in open_bills if not req.vendor_name or _same_vendor(b.get("vendor_name"), req.vendor_name)]
        if len(candidates) == 1:
            target = candidates[0]
        elif not candidates:
            req.action = "bill_and_payment"       # paid with no bill on file: record both
        else:
            exact = [b for b in candidates if req.amount and abs(payable_db.bill_status(b)["balance"] - req.amount) < 0.005]
            if len(exact) == 1:
                target = exact[0]
            else:
                raise NeedAnswer(_t("ask_vendor", lang) + "\n" + "\n".join(
                    f"• {b['pay_no']} {b.get('vendor_name')} {_money(payable_db.bill_status(b)['balance'])}"
                    for b in candidates[:5]))

    vendor = req.vendor_name or (target or {}).get("vendor_name")
    amount = req.amount if req.amount else (payable_db.bill_status(target)["balance"] if target else None)
    if not vendor:
        raise NeedAnswer(_t("ask_vendor", lang))
    if not amount:
        raise NeedAnswer(_t("ask_amount", lang))

    lines = []
    # Deadline: the user's date / number of days, else payment_terms.default_days after the bill date.
    due, used_default = payment_terms.due_date(date.fromisoformat(when[:10]), req.due_date, req.due_days)
    if req.action in ("bill", "bill_and_payment"):
        target = payable_db.add_bill({
            "job_no": job_no, "quo_no": "Q-" + job_no, "vendor_name": vendor,
            "description": req.description or "", "amount": amount, "currency": "MOP",
            "date": when, "due_date": due.isoformat(),
        })
        lines.append(_t("bill", lang, no=target["pay_no"], vendor=vendor, amount=_money(amount), job=job_label))
        lines.append(payment_terms.mention(due, used_default, lang))
    if req.action in ("payment", "bill_and_payment"):
        balance = payable_db.bill_status(target)["balance"]
        payable_db.add_payment({
            "pay_ref": target["pay_no"], "job_no": job_no, "vendor_name": target.get("vendor_name") or vendor,
            "amount": amount, "date": when, "method": req.method, "bank_name": req.bank_name,
            "check_number": req.check_number, "currency": "MOP",
        })
        method = _METHODS.get(req.method or "", ("", "", ""))[_LANGS.index(lang) if lang in _LANGS else 0]
        how = " · ".join(x for x in (method, f"#{req.check_number}" if req.check_number else "", req.bank_name) if x)
        lines.append(_t("paid", lang, amount=_money(amount), vendor=target.get("vendor_name") or vendor,
                        no=target["pay_no"], how=f"（{how}）" if how and lang != "english" else f" ({how})" if how else ""))
        if amount - balance > 0.005:
            lines.append(_t("over", lang, extra=_money(amount - balance)))

    led = ledger_service.job_ledger(job_no)
    lines.append(_t("ledger", lang, job=job.get("title") or job_no, **{k: _money(led[k]) for k in ledger_service.FIELDS}))
    return "\n".join(lines)


def _change_due(req: PayableRequest, job_label: str, bills: List[Dict[str, Any]], lang: str) -> str:
    """Set a recorded bill's deadline (the user overriding the default Omni stated). Several bills match:
    the most recently recorded one — the one Omni just stated a deadline for."""
    if not (req.due_date or req.due_days):
        raise NeedAnswer(_t("ask_due", lang))
    candidates = [b for b in bills if not req.vendor_name or _same_vendor(b.get("vendor_name"), req.vendor_name)]
    if not candidates:
        raise NeedAnswer(_t("ask_vendor", lang))
    bill = max(candidates, key=lambda b: str(b.get("date_created") or ""))
    start = date.fromisoformat(str(bill.get("date") or date.today().isoformat())[:10])
    due, _ = payment_terms.due_date(start, req.due_date, req.due_days)
    payable_db.set_due_date(bill["pay_no"], due.isoformat())
    return _t("due_set", lang, no=bill["pay_no"], vendor=bill.get("vendor_name") or "", job=job_label) + \
        "\n" + payment_terms.mention(due, False, lang)


def payable_handler_node(state: FinanceAgentState):
    session_id = state.get("session_id")
    progress.step(session_id, "node:payable_handler")
    user_input = state.get("user_input") or ""
    index = state.get("index", 0)
    lang = language.reply_language(session_id, user_input)
    message = user_input
    # Ask at most twice (job, then amount/vendor). The node re-runs from the top on resume and
    # interrupt() hands back the earlier answers in order — nothing is saved before all is known.
    for _ in range(3):
        try:
            prompt = get_prompt("finance.payable_request", message=message, today=date.today().isoformat(),
                                conversation_history=state.get("conversation_history") or "(none)")
            req = invoke_llm(prompt, PayableRequest)
            logger.info("[payable] request: %s", req.model_dump(exclude_none=True))
            progress.step(session_id, "payable.save")
            text = record(req, message, lang)
        except NeedAnswer as ask:
            answer = interrupt({"messages": ask.question})
            if isinstance(answer, dict):
                answer = " ".join(str(r) for r in answer.get("human_feedback") or [])
            message = f"{message}\n(Omni asked: {ask.question.splitlines()[0]} — the user answered: {answer})"
            continue
        except Exception:
            logger.exception("[payable] failed")
            text = "Sorry — I couldn't record that vendor bill. Try: 大昌升降機 bill 6,000 for JICP-26-25-1."
        return {"index": index + 1, "handler_result": {"input": user_input, "output": text}}
    return {"index": index + 1, "handler_result": {"input": user_input, "output": _t("ask_job", lang)}}
