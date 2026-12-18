"""Match parsed bank transactions against real invoice/receipt records.

Deterministic Python does the counting/categorization; an LLM only phrases the
final closing sentence once the facts are already known — never the other way
around.

The cases a small consultancy actually meets (cheques, owners' associations,
contractors) and how each is reported:

  money in, invoice paid, receipt issued        -> matched_invoice / matched_batch
  money in, no receipt yet                      -> awaiting_receipt
  less than the invoice's balance (instalment)  -> partial_payment
  a little under (bank charge / HKD exchange)   -> short_payment
  amount matches but someone else paid          -> third_party_payer
  deposited cheque bounced (退票)                -> returned_cheque (receipts to void)
  money in with no invoice (advance)            -> no_match
  money out, a vendor payment we recorded       -> vendor_payment (its bill AP-…)
  money out fitting an open vendor bill / vendor -> vendor_unrecorded (record the payment)
  money out (transfer, salary, expense)         -> internal_transfer
and, for the whole statement period:
  invoices sent and still owed (with age)       -> outstanding_invoices
  receipts issued whose money isn't in the bank -> receipts_not_banked
  vendor bills still unpaid at the end          -> unpaid_vendor_bills

Only invoices issued on or before a deposit, and not already settled before the
statement period, are candidates — newest first — so a 2026 payment never
matches a 2023 invoice with the same amount.
"""

import contextvars
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import combinations
from typing import Dict, List, Optional

from storage.tinydb_invoice_store import invoice_db
from storage.tinydb_receipt_store import receipt_db
from storage.tinydb_payable_store import payable_db

from feature.reconcile_engine.models.statement_extraction import (
    BankStatementExtraction,
    Transaction,
)
from feature.reconcile_engine.models.reconciliation_result import (
    CLEARED,
    NarrativeSummary,
    OutstandingInvoice,
    ReconciliationResult,
    TransactionMatch,
    UnbankedReceipt,
    UnpaidVendorBill,
)
from util_services.llm_wrapper import invoke_llm_async, workflow_model

AMOUNT_TOLERANCE = 0.01
MAX_BATCH_SIZE = 3
MAX_BATCH_CANDIDATES = 12
# Short payment: at most this much under the invoice (bank charge / exchange difference).
SHORT_MAX_MOP = 100.0
SHORT_MAX_RATIO = 0.01
# A receipt dated up to this many days before a deposit belongs to it (cheque received, banked later).
RECEIPT_LEAD_DAYS = 14
# A recorded vendor payment and its bank line: cheques clear a few days after they are written.
VENDOR_PAYMENT_DAYS = 10
# Reasons shown on each row, in the app's language (en / zh-Hant / zh-Hans).
_REASONS = {
    "third_party": ("Matched to {inv} ({client}), but paid by {payer} — confirm it is the client's payment",
                    "配對發票 {inv}（{client}），但付款人是 {payer}——請確認是否為客戶付款",
                    "配对发票 {inv}（{client}），但付款人是 {payer}——请确认是否为客户付款"),
    "matched": ("Matched to invoice {inv}", "已配對發票 {inv}", "已配对发票 {inv}"),
    "awaiting": ("Matched to invoice {inv}, awaiting receipt", "已配對發票 {inv}，尚未開收據", "已配对发票 {inv}，尚未开收据"),
    "batch": ("Batch of {n} invoices ({nos})", "一筆付 {n} 張發票（{nos}）", "一笔付 {n} 张发票（{nos}）"),
    "batch_awaiting": ("Batch of {n} invoices ({nos}), awaiting receipt", "一筆付 {n} 張發票（{nos}），尚未開收據",
                       "一笔付 {n} 张发票（{nos}），尚未开收据"),
    "short": ("MOP {gap} short of {inv} — bank charge or exchange difference?",
              "比發票 {inv} 少收 MOP {gap}——銀行手續費或匯率差額？", "比发票 {inv} 少收 MOP {gap}——银行手续费或汇率差额？"),
    "partial": ("Part payment of {inv} — MOP {left} still owed", "發票 {inv} 部分付款——尚欠 MOP {left}",
                "发票 {inv} 部分付款——尚欠 MOP {left}"),
    "no_match": ("No matching invoice found for this amount — an advance, or not invoiced yet?",
                 "找不到相符金額的發票——是訂金，還是尚未開發票？", "找不到相符金额的发票——是订金，还是尚未开发票？"),
    "returned": ("Cheque of {date} returned — void receipts ({void}); {invs} unpaid again",
                 "{date} 的支票退票——請作廢收據（{void}）；{invs} 重新列為未付",
                 "{date} 的支票退票——请作废收据（{void}）；{invs} 重新列为未付"),
    "internal": ("Internal transfer / salary / expense — no supporting document needed",
                 "內部轉賬／薪金／開支——無需單據", "内部转账／薪金／开支——无需单据"),
    "vendor_paid": ("Paid {vendor} for {bill}{job} — recorded", "已付 {vendor}（{bill}{job}）——已記錄",
                    "已付 {vendor}（{bill}{job}）——已记录"),
    "vendor_open": ("Looks like the payment of {bill} to {vendor}{job} — record it as paid",
                    "似乎是付給 {vendor} 的 {bill}{job}——請記錄為已付", "似乎是付给 {vendor} 的 {bill}{job}——请记录为已付"),
    "vendor_known": ("Paid to {vendor} with no vendor bill of this amount — record the bill and payment",
                     "付款給 {vendor}，但沒有此金額的應付——請記錄應付及付款",
                     "付款给 {vendor}，但没有此金额的应付——请记录应付及付款"),
}
_LANG_INDEX = {"en": 0, "zh-hant": 1, "zh-hans": 2}
_lang = contextvars.ContextVar("reconcile_lang", default=0)


def _r(key: str, **kw) -> str:
    return _REASONS[key][_lang.get()].format(**kw)


_RETURN_RE = re.compile(r"退票|退回|RETURN|BOUNCE|DISHONOU?R", re.IGNORECASE)
_MASK_RE = re.compile(r"[XxＸｘ*＊]+")


@dataclass
class _Invoice:
    inv_no: str
    total: float
    issued: Optional[str]
    status: str
    client: str
    project: str
    paid_in_run: float = 0.0          # matched to deposits in this statement


@dataclass
class _Receipt:
    rec_no: str
    inv_no: Optional[str]
    date: str
    amount: float
    method: str
    client: str
    used: bool = False                # a deposit in this statement accounts for it
    voided: bool = False              # its cheque was returned


@dataclass
class _VendorPayment:
    pay_ref: str
    job_no: Optional[str]
    vendor: str
    amount: float
    date: str
    used: bool = False


@dataclass
class _VendorBill:
    pay_no: str
    job_no: Optional[str]
    vendor: str
    description: str
    amount: float
    paid: float
    date: Optional[str]
    due_date: Optional[str]


@dataclass
class _Ledger:
    invoices: Dict[str, _Invoice]
    receipts: List[_Receipt]
    start: str
    end: str
    deposit_matches: List[TransactionMatch] = field(default_factory=list)
    vendor_payments: List[_VendorPayment] = field(default_factory=list)
    vendor_bills: List[_VendorBill] = field(default_factory=list)


def _f(value) -> float:
    try:
        return float(str(value or 0).replace(",", ""))
    except ValueError:
        return 0.0


def _load(start: str, end: str) -> _Ledger:
    invoices: Dict[str, _Invoice] = {}
    for rec in invoice_db.list_all():
        inv_no = rec.get("inv_no")
        if not inv_no or inv_no in invoices:
            continue
        invoices[inv_no] = _Invoice(
            inv_no=inv_no, total=_f(rec.get("total_amount")), issued=(rec.get("date_issued") or "")[:10] or None,
            status=(rec.get("status") or "CREATED").upper(), client=rec.get("client_name") or "",
            project=rec.get("project_name") or "")
    receipts = [
        _Receipt(rec_no=r.get("rec_no") or "", inv_no=r.get("inv_ref"), date=(r.get("date") or "")[:10],
                 amount=_f(r.get("amount_mop")), method=(r.get("check_number") or "").strip(),
                 client=r.get("received_from") or "")
        for r in receipt_db.list_all() if r.get("rec_no")
    ]
    payments = payable_db.payments()
    vendor_payments = [
        _VendorPayment(pay_ref=p.get("pay_ref") or "", job_no=p.get("job_no"), vendor=p.get("vendor_name") or "",
                       amount=_f(p.get("amount")), date=(p.get("date") or "")[:10])
        for p in payments if p.get("pay_ref")
    ]
    vendor_bills = []
    for b in payable_db.bills():
        paid = sum(_f(p.get("amount")) for p in payments
                   if p.get("pay_ref") == b.get("pay_no") and (p.get("date") or "")[:10] <= end)
        vendor_bills.append(_VendorBill(
            pay_no=b.get("pay_no") or "", job_no=b.get("job_no"), vendor=b.get("vendor_name") or "",
            description=b.get("description") or "", amount=_f(b.get("amount")), paid=round(paid, 2),
            date=(b.get("date") or "")[:10] or None, due_date=(b.get("due_date") or "")[:10] or None))
    return _Ledger(invoices=invoices, receipts=receipts, start=start, end=end,
                   vendor_payments=vendor_payments, vendor_bills=vendor_bills)


# ── Names ──────────────────────────────────────────────────────────────────

def _squash(text: Optional[str]) -> str:
    return re.sub(r"[\s()（）]", "", text or "").lower()


def _names_match(counterparty: Optional[str], client: Optional[str]) -> Optional[bool]:
    """Does the bank's (often masked: 宏XX建築工程有限公司) payer name fit the client?
    None when the bank shows no name."""
    cp, cl = _squash(counterparty), _squash(client)
    if not cp or not cl:
        return None
    if cp in cl or cl in cp:
        return True
    parts = _MASK_RE.split(cp)
    if len(parts) > 1:
        # 永XX營造 → 永達營造有限公司: printed start, masked middle, the rest may be cut off.
        if re.match(".{1,10}".join(re.escape(p) for p in parts), cl):
            return True
        # A photographed passbook can misread one character of a masked name
        # (濠XX → 淨XX): the printed ending (…管理機關, …建築) still identifies it.
        tail = parts[-1]
        return len(tail) >= 3 and (cl.endswith(tail) or tail in cl)
    return False


_NAME_HINT_RE = re.compile(r"[XxＸ*＊]|有限公司|公司|工程|建築|營造|管理機關|業主|顧問")
_CODE_RE = re.compile(r"^(?:[A-Za-z]{2,6}|[\d\-/.]+)$")


def _payer(txn: Transaction) -> Optional[str]:
    """Who paid: the counterparty, else a name printed in the remarks (passbooks
    print "宏XX建築 407718" there) — never a cheque number or a code."""
    if txn.counterparty_name:
        return txn.counterparty_name
    words = [w for w in re.split(r"[\s;；,，]+", txn.remarks or "") if w and not _CODE_RE.match(w)]
    name = " ".join(words)
    return name if name and _NAME_HINT_RE.search(name) else None


# ── Candidates ─────────────────────────────────────────────────────────────

def _receipted_before(ledger: _Ledger, inv: _Invoice, before: str) -> float:
    return sum(r.amount for r in ledger.receipts if r.inv_no == inv.inv_no and r.date and r.date < before)


def _remaining(ledger: _Ledger, inv: _Invoice) -> float:
    """What the client still owed when the statement period began, less what
    this statement has already matched to it."""
    return round(inv.total - _receipted_before(ledger, inv, ledger.start) - inv.paid_in_run, 2)


def _candidates(ledger: _Ledger, txn: Transaction) -> List[_Invoice]:
    """Invoices that could be paid by this deposit: sent, issued on or before it,
    still owed — newest first."""
    out = [
        inv for inv in ledger.invoices.values()
        if inv.status != "CREATED" and inv.issued and inv.issued <= txn.date
        and _remaining(ledger, inv) > AMOUNT_TOLERANCE
    ]
    return sorted(out, key=lambda i: i.issued or "", reverse=True)


def _take_receipt(ledger: _Ledger, inv: _Invoice, amount: float, on: str) -> Optional[_Receipt]:
    """The receipt issued for this payment (same invoice and amount, dated around the deposit)."""
    earliest = (date.fromisoformat(on) - timedelta(days=RECEIPT_LEAD_DAYS)).isoformat()
    for r in ledger.receipts:
        if (not r.used and r.inv_no == inv.inv_no and r.date and earliest <= r.date
                and abs(r.amount - amount) <= AMOUNT_TOLERANCE):
            r.used = True
            return r
    return None


def _prefer_named(invs: List[_Invoice], counterparty: Optional[str]) -> List[_Invoice]:
    """Same amount from several invoices: the payer's own invoices first."""
    return sorted(invs, key=lambda i: 0 if _names_match(counterparty, i.client) else 1)


# ── Deposits ───────────────────────────────────────────────────────────────

def _match(txn: Transaction, category: str, reason: str, invs: List[_Invoice] = (),
           recs: List[_Receipt] = ()) -> TransactionMatch:
    return TransactionMatch(
        date=txn.date, amount=txn.deposit or txn.withdrawal, direction="in" if txn.deposit > 0 else "out",
        counterparty_name=_payer(txn), category=category, reason=reason,
        matched_invoice_nos=[i.inv_no for i in invs], matched_receipt_nos=[r.rec_no for r in recs])


def _settle(ledger: _Ledger, txn: Transaction, invs: List[_Invoice], amounts: List[float]) -> List[_Receipt]:
    recs = []
    for inv, amount in zip(invs, amounts):
        inv.paid_in_run += amount
        r = _take_receipt(ledger, inv, amount, txn.date)
        if r:
            recs.append(r)
    return recs


def _match_deposit(ledger: _Ledger, txn: Transaction) -> TransactionMatch:
    amount, payer = txn.deposit, _payer(txn)
    cands = _candidates(ledger, txn)

    # 1. One invoice, exact balance.
    exact = _prefer_named([i for i in cands if abs(_remaining(ledger, i) - amount) <= AMOUNT_TOLERANCE], payer)
    if exact:
        inv = exact[0]
        recs = _settle(ledger, txn, [inv], [amount])
        if _names_match(payer, inv.client) is False:
            return _match(txn, "third_party_payer",
                          _r("third_party", inv=inv.inv_no, client=inv.client, payer=payer),
                          [inv], recs)
        if recs:
            return _match(txn, "matched_invoice", _r("matched", inv=inv.inv_no), [inv], recs)
        return _match(txn, "awaiting_receipt", _r("awaiting", inv=inv.inv_no), [inv])

    # 2. Several invoices paid together (one cheque for 2–3 invoices).
    pool = cands[:MAX_BATCH_CANDIDATES]
    combos = [c for size in range(2, MAX_BATCH_SIZE + 1) for c in combinations(pool, size)
              if abs(sum(_remaining(ledger, i) for i in c) - amount) <= AMOUNT_TOLERANCE]
    if combos:
        combo = sorted(combos, key=lambda c: 0 if all(_names_match(payer, i.client) for i in c) else 1)[0]
        invs = list(combo)
        recs = _settle(ledger, txn, invs, [_remaining(ledger, i) for i in invs])
        nos = ", ".join(i.inv_no for i in invs)
        if len(recs) == len(invs):
            return _match(txn, "matched_batch", _r("batch", n=len(invs), nos=nos), invs, recs)
        return _match(txn, "awaiting_receipt", _r("batch_awaiting", n=len(invs), nos=nos), invs, recs)

    # 3. A little under one invoice: bank charge or exchange difference.
    for inv in _prefer_named(cands, payer):
        gap = _remaining(ledger, inv) - amount
        if 0 < gap <= max(SHORT_MAX_MOP, SHORT_MAX_RATIO * inv.total):
            recs = _settle(ledger, txn, [inv], [amount])
            return _match(txn, "short_payment",
                          _r("short", gap=f"{gap:,.2f}", inv=inv.inv_no), [inv], recs)

    # 4. Part of one of the payer's invoices (instalment).
    for inv in cands:
        if _names_match(payer, inv.client) and amount < _remaining(ledger, inv):
            left = _remaining(ledger, inv) - amount
            recs = _settle(ledger, txn, [inv], [amount])
            return _match(txn, "partial_payment",
                          _r("partial", inv=inv.inv_no, left=f"{left:,.2f}"), [inv], recs)

    return _match(txn, "no_match", _r("no_match"))


# ── Withdrawals ────────────────────────────────────────────────────────────

def _match_withdrawal(ledger: _Ledger, txn: Transaction) -> TransactionMatch:
    """A returned cheque mirrors an earlier deposit (same amount and payer) or says 退票."""
    text = f"{txn.type or ''} {txn.remarks or ''}"
    for dep in ledger.deposit_matches:
        same = abs(dep.amount - txn.withdrawal) <= AMOUNT_TOLERANCE and dep.date <= txn.date
        who = _payer(txn)
        payer = _names_match(who, dep.counterparty_name) is not False
        if same and (_RETURN_RE.search(text) or (payer and who)):
            for no in dep.matched_invoice_nos:      # unpaid again
                inv = ledger.invoices.get(no)
                if inv:
                    inv.paid_in_run = 0.0
            for r in ledger.receipts:
                if r.rec_no in dep.matched_receipt_nos:
                    r.voided = True
            void = ", ".join(dep.matched_receipt_nos) or "—"
            return TransactionMatch(
                date=txn.date, amount=txn.withdrawal, direction="out", counterparty_name=txn.counterparty_name,
                category="returned_cheque",
                reason=_r("returned", date=dep.date, void=void, invs=", ".join(dep.matched_invoice_nos) or "—"),
                matched_invoice_nos=dep.matched_invoice_nos, matched_receipt_nos=dep.matched_receipt_nos)
    vendor = _match_vendor(ledger, txn)
    if vendor:
        return vendor
    return TransactionMatch(
        date=txn.date, amount=txn.withdrawal, direction="out", counterparty_name=txn.counterparty_name,
        category="internal_transfer",
        reason=_r("internal"))


def _days_apart(a: str, b: str) -> int:
    try:
        return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)
    except ValueError:
        return 10 ** 6


def _match_vendor(ledger: _Ledger, txn: Transaction) -> Optional[TransactionMatch]:
    """Money out to a subcontractor: a payment we recorded (cleared), or one that fits an open
    vendor bill / a known vendor but was never recorded (review: record it)."""
    who = _payer(txn)

    def fits(vendor: str) -> bool:
        return _names_match(who, vendor) is not False     # no name on the bank line: amount decides

    def same(amount: float) -> bool:
        return abs(amount - txn.withdrawal) <= AMOUNT_TOLERANCE

    recorded = [p for p in ledger.vendor_payments
                if not p.used and same(p.amount) and fits(p.vendor) and _days_apart(p.date, txn.date) <= VENDOR_PAYMENT_DAYS]
    if recorded:
        p = min(recorded, key=lambda p: _days_apart(p.date, txn.date))
        p.used = True
        return TransactionMatch(
            date=txn.date, amount=txn.withdrawal, direction="out", counterparty_name=txn.counterparty_name,
            category="vendor_payment",
            reason=_r("vendor_paid", vendor=p.vendor, bill=p.pay_ref, job=f" · {p.job_no}" if p.job_no else ""),
            matched_payable_nos=[p.pay_ref])

    open_bills = [b for b in ledger.vendor_bills
                  if same(b.amount - b.paid) and b.amount - b.paid > AMOUNT_TOLERANCE and fits(b.vendor)
                  and (not b.date or b.date <= txn.date)]
    if open_bills:
        b = max(open_bills, key=lambda b: b.date or "")
        return TransactionMatch(
            date=txn.date, amount=txn.withdrawal, direction="out", counterparty_name=txn.counterparty_name,
            category="vendor_unrecorded",
            reason=_r("vendor_open", vendor=b.vendor, bill=b.pay_no, job=f" · {b.job_no}" if b.job_no else ""),
            matched_payable_nos=[b.pay_no])

    if who:
        known = sorted({b.vendor for b in ledger.vendor_bills if b.vendor and _names_match(who, b.vendor)})
        if known:
            return TransactionMatch(
                date=txn.date, amount=txn.withdrawal, direction="out", counterparty_name=txn.counterparty_name,
                category="vendor_unrecorded",
                reason=_r("vendor_known", vendor=known[0]))
    return None


def _unpaid_vendor_bills(ledger: _Ledger) -> List[UnpaidVendorBill]:
    end = date.fromisoformat(ledger.end)
    out = []
    for b in ledger.vendor_bills:
        balance = round(b.amount - b.paid, 2)
        if balance <= AMOUNT_TOLERANCE or not b.date or b.date > ledger.end:
            continue
        overdue = (end - date.fromisoformat(b.due_date)).days if b.due_date else 0
        out.append(UnpaidVendorBill(
            pay_no=b.pay_no, job_no=b.job_no, vendor_name=b.vendor, description=b.description, date=b.date,
            due_date=b.due_date, amount=b.amount, balance=balance, days_overdue=max(0, overdue)))
    return sorted(out, key=lambda v: (-v.days_overdue, v.date or ""))


# ── Period lists ───────────────────────────────────────────────────────────

def _outstanding(ledger: _Ledger) -> List[OutstandingInvoice]:
    end = date.fromisoformat(ledger.end)
    out = []
    for inv in ledger.invoices.values():
        if inv.status == "CREATED" or not inv.issued or inv.issued > ledger.end:
            continue
        receipted = sum(r.amount for r in ledger.receipts
                        if r.inv_no == inv.inv_no and not r.voided and r.date and r.date <= ledger.end)
        unreceipted_run = max(0.0, inv.paid_in_run - sum(
            r.amount for r in ledger.receipts if r.inv_no == inv.inv_no and r.used and not r.voided))
        owed = round(inv.total - receipted - unreceipted_run, 2)
        if owed <= max(SHORT_MAX_MOP, SHORT_MAX_RATIO * inv.total):   # settled, or a flagged short payment
            continue
        out.append(OutstandingInvoice(
            inv_no=inv.inv_no, client_name=inv.client, project_name=inv.project, date_issued=inv.issued,
            total_amount=inv.total, owed_amount=owed, days_outstanding=(end - date.fromisoformat(inv.issued)).days))
    return sorted(out, key=lambda o: -o.days_outstanding)


def _not_banked(ledger: _Ledger) -> List[UnbankedReceipt]:
    return [
        UnbankedReceipt(rec_no=r.rec_no, inv_no=r.inv_no, client_name=r.client, date=r.date,
                        amount=r.amount, method=r.method or None)
        for r in sorted(ledger.receipts, key=lambda r: r.date)
        if ledger.start <= r.date <= ledger.end and not r.used and not r.voided and r.method != "現金"
    ]


# ── Entry point ────────────────────────────────────────────────────────────

def _iso(text: Optional[str]) -> Optional[str]:
    try:
        return date.fromisoformat((text or "")[:10]).isoformat()
    except ValueError:
        return None


def _period(extraction: BankStatementExtraction, txns: List[Transaction]) -> tuple:
    """The statement period: as printed on it, else first transaction .. end of
    the last transaction's month (a receipt dated after the last bank line but
    inside the statement is still "not banked")."""
    first = txns[0].date if txns else date.today().isoformat()
    last = txns[-1].date if txns else first
    start = _iso(extraction.period_start) or first
    end = _iso(extraction.period_end)
    if not end:
        d = date.fromisoformat(last)
        end = ((d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).isoformat()
    return min(start, first), max(end, last)


async def match_transactions(
    extraction: BankStatementExtraction, lang: str = "en",
) -> ReconciliationResult:
    """`lang` (en / zh-Hant / zh-Hans) is the app's language: reasons and the summary use it."""
    _lang.set(_LANG_INDEX.get((lang or "en").lower(), 0))
    txns = sorted((t for t in extraction.transactions if t.date), key=lambda t: t.date)
    start, end = _period(extraction, txns)
    ledger = _load(start, end)

    matches: List[TransactionMatch] = []
    for txn in txns:
        if txn.deposit > 0:
            m = _match_deposit(ledger, txn)
            ledger.deposit_matches.append(m)
            matches.append(m)
        elif txn.withdrawal > 0:
            matches.append(_match_withdrawal(ledger, txn))

    outstanding = _outstanding(ledger)
    owed_total = round(sum(o.owed_amount for o in outstanding), 2)
    not_banked = _not_banked(ledger)
    vendor_unpaid = _unpaid_vendor_bills(ledger)
    vendor_total = round(sum(v.balance for v in vendor_unpaid), 2)
    cleared_count = sum(1 for m in matches if m.category in CLEARED)
    review_count = len(matches) - cleared_count

    narrative = await _build_narrative(len(matches), cleared_count, review_count, matches, outstanding,
                                       owed_total, not_banked, vendor_unpaid, vendor_total)

    return ReconciliationResult(
        total_rows=len(matches),
        cleared_count=cleared_count,
        review_count=review_count,
        invoices_scanned=len(ledger.invoices),
        receipts_scanned=len(ledger.receipts),
        matches=matches,
        outstanding_invoices=outstanding,
        owed_total=owed_total,
        receipts_not_banked=not_banked,
        unpaid_vendor_bills=vendor_unpaid,
        unpaid_vendor_total=vendor_total,
        narrative=narrative,
    )


async def _build_narrative(
    total: int, cleared: int, review: int, matches: List[TransactionMatch],
    outstanding: List[OutstandingInvoice], owed_total: float, not_banked: List[UnbankedReceipt],
    vendor_unpaid: List[UnpaidVendorBill], vendor_total: float,
) -> str:
    review_reasons = [m.reason for m in matches if m.category not in CLEARED]
    facts = (
        f"Total transactions: {total}. Cleared automatically: {cleared}. "
        f"Need review: {review}. Review reasons: "
        + ("; ".join(review_reasons) if review_reasons else "none")
        + f". Invoices still owed by clients: {len(outstanding)}, MOP {owed_total:,.2f} in total"
        + (f" (oldest {outstanding[0].days_outstanding} days)" if outstanding else "")
        + f". Receipts issued but not yet in the bank: {len(not_banked)}."
        + f" Vendor bills still to pay: {len(vendor_unpaid)}, MOP {vendor_total:,.2f}."
    )
    prompt = f"""
You are a finance assistant wrapping up a bank reconciliation run. Given these facts, write
in {("English", "Traditional Chinese (繁體中文)", "Simplified Chinese (简体中文)")[_lang.get()]}
ONE short, plain-language closing sentence (no bullet points, no restating every number) that
gives the user a sense of how much of this month's activity is already accounted for and
whether they need to do anything. Be concise and reassuring where appropriate.

Facts:
{facts}
"""
    try:
        result = await invoke_llm_async(prompt, NarrativeSummary, llm_model=workflow_model())
        return result.closing_sentence
    except Exception:
        return ""
