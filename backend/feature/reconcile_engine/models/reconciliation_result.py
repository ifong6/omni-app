"""Structured output of the deterministic statement-matching pass."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field

MatchCategory = Literal[
    "matched_invoice",     # paid, receipt issued
    "matched_batch",       # one deposit for several invoices, receipts issued
    "internal_transfer",   # money out: transfers, salaries, expenses
    "vendor_payment",      # money out to a vendor, payment recorded against its bill
    "vendor_unrecorded",   # money out that looks like a vendor payment, not recorded yet
    "awaiting_receipt",    # paid, no receipt issued yet
    "partial_payment",     # less than the invoice's balance — the rest is still owed
    "short_payment",       # a little under the invoice (bank charge / exchange difference?)
    "third_party_payer",   # amount matches, but someone other than the client paid
    "returned_cheque",     # a deposited cheque bounced (退票) — receipts must be voided
    "no_match",            # money in with no invoice (advance / unknown)
]

# Categories that need no follow-up.
CLEARED = ("matched_invoice", "matched_batch", "internal_transfer", "vendor_payment")


class TransactionMatch(BaseModel):
    date: str
    amount: float
    direction: Literal["in", "out"]
    counterparty_name: Optional[str] = None
    category: MatchCategory
    reason: str
    matched_invoice_nos: List[str] = Field(default_factory=list)
    matched_receipt_nos: List[str] = Field(default_factory=list)
    matched_payable_nos: List[str] = Field(default_factory=list)   # vendor bills (AP-…) a withdrawal paid


class OutstandingInvoice(BaseModel):
    """An invoice sent to the client and not (fully) paid by the end of the statement."""
    inv_no: str
    client_name: Optional[str] = None
    project_name: Optional[str] = None
    date_issued: Optional[str] = None
    total_amount: float
    owed_amount: float
    days_outstanding: int


class UnbankedReceipt(BaseModel):
    """A receipt issued in the statement period whose money is not in the bank."""
    rec_no: str
    inv_no: Optional[str] = None
    client_name: Optional[str] = None
    date: Optional[str] = None
    amount: float
    method: Optional[str] = None   # 支票 no. / 轉賬 / 跨行轉賬


class UnpaidVendorBill(BaseModel):
    """A vendor bill (應付) not fully paid by the end of the statement."""
    pay_no: str
    job_no: Optional[str] = None
    vendor_name: Optional[str] = None
    description: Optional[str] = None
    date: Optional[str] = None
    due_date: Optional[str] = None
    amount: float
    balance: float
    days_overdue: int = 0          # past due_date at the statement end (0 when not yet due)


class ReconciliationResult(BaseModel):
    total_rows: int
    cleared_count: int
    review_count: int
    invoices_scanned: int
    receipts_scanned: int
    matches: List[TransactionMatch] = Field(default_factory=list)
    outstanding_invoices: List[OutstandingInvoice] = Field(default_factory=list)
    owed_total: float = 0.0
    receipts_not_banked: List[UnbankedReceipt] = Field(default_factory=list)
    unpaid_vendor_bills: List[UnpaidVendorBill] = Field(default_factory=list)
    unpaid_vendor_total: float = 0.0
    narrative: str = ""


class NarrativeSummary(BaseModel):
    """LLM-phrased closing sentence — Python already computed all the facts."""

    closing_sentence: str
