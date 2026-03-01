"""
Reconciliation REST API — workspace-level endpoints for exception management.

Router: /agent/reconciliation
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query

from feature.reconcile_engine.store.memory_store import get_reconcile_store
from feature.reconcile_engine.services.exception_service import (
    ExceptionService,
    InvalidTransitionError,
)
from feature.reconcile_engine.services.diff_service import DiffService
from feature.reconcile_engine.services.summary_service import SummaryService
from feature.reconcile_engine.utils.api_models import (
    ActionRequest,
    ActionResponse,
    AuditLogListResponse,
    BulkActionRequest,
    BulkActionResponse,
    ExceptionListResponse,
    SummaryResponse,
    TodoItem,
)

reconciliation_dashboard_router = APIRouter(prefix="/agent/reconciliation")


def _get_store():
    return get_reconcile_store()


# ── 1. GET /summary ──────────────────────────────────────

@reconciliation_dashboard_router.get("/summary", response_model=SummaryResponse)
def get_summary(run_id: str = Query(...)):
    store = _get_store()
    svc = SummaryService(store)
    data = svc.get_workspace_summary(run_id)
    return SummaryResponse(**data)


# ── 2. GET /todos ─────────────────────────────────────────

@reconciliation_dashboard_router.get("/todos", response_model=list[TodoItem])
def get_todos(
    run_id: str = Query(...),
    limit: int = Query(default=10, ge=1, le=100),
):
    store = _get_store()
    svc = SummaryService(store)
    items = svc.get_todos(run_id, limit=limit)
    return [TodoItem(**item) for item in items]


# ── 3. GET /audit-logs ────────────────────────────────────

@reconciliation_dashboard_router.get("/audit-logs", response_model=AuditLogListResponse)
def get_audit_logs(
    run_id: str = Query(...),
    exception_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    store = _get_store()
    logs = store.get_audit_logs(
        run_id,
        exception_id=exception_id,
        limit=limit,
        offset=offset,
    )
    return AuditLogListResponse(items=[lg.model_dump() for lg in logs])


# ── 4. GET /exceptions ────────────────────────────────────

@reconciliation_dashboard_router.get("/exceptions", response_model=ExceptionListResponse)
def list_exceptions(
    run_id: str = Query(...),
    status: Optional[str] = Query(default=None),
    issue_type: Optional[str] = Query(default=None),
    ai_fixable: Optional[bool] = Query(default=None),
    sort_by: str = Query(default="id"),
    sort_dir: str = Query(default="asc"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    store = _get_store()
    items = store.get_exceptions(
        run_id,
        status=status,
        issue_type=issue_type,
        ai_fixable=ai_fixable,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )
    return ExceptionListResponse(
        items=[e.model_dump() for e in items],
        total=len(items),
    )


# ── 5. GET /exceptions/{id} ──────────────────────────────

@reconciliation_dashboard_router.get("/exceptions/{exception_id}")
def get_exception(exception_id: str):
    store = _get_store()
    exc = store.get_exception_by_id(exception_id)
    if exc is None:
        raise HTTPException(status_code=404, detail="Exception not found")
    return exc.model_dump()


# ── 6. GET /exceptions/{id}/diff ──────────────────────────

@reconciliation_dashboard_router.get("/exceptions/{exception_id}/diff")
def get_exception_diff(exception_id: str):
    store = _get_store()
    diff_svc = DiffService(store)
    diff = diff_svc.build_diff(exception_id)
    if diff is None:
        raise HTTPException(status_code=404, detail="Exception not found")
    return diff.model_dump()


# ── 7. POST /exceptions/{id}/action ──────────────────────

@reconciliation_dashboard_router.post("/exceptions/{exception_id}/action", response_model=ActionResponse)
def perform_action(exception_id: str, body: ActionRequest):
    store = _get_store()
    svc = ExceptionService(store)
    try:
        updated = svc.perform_action(
            exception_id=exception_id,
            action=body.action,
            performed_by=body.performed_by,
            reasoning=body.reasoning,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except InvalidTransitionError as e:
        raise HTTPException(status_code=422, detail=str(e))

    return ActionResponse(
        exception_id=exception_id,
        new_status=updated.status,
        action=body.action,
    )


# ── 8. POST /exceptions/bulk-actions ─────────────────────

@reconciliation_dashboard_router.post("/exceptions/bulk-actions", response_model=BulkActionResponse)
def bulk_actions(body: BulkActionRequest):
    store = _get_store()
    svc = ExceptionService(store)
    results = svc.bulk_action(
        exception_ids=body.exception_ids,
        action=body.action,
        performed_by=body.performed_by,
        reasoning=body.reasoning,
        ai_fixable_only=body.ai_fixable_only,
    )
    return BulkActionResponse(results=results)


# ── 9. POST /seed-demo (dev-only) ────────────────────────

@reconciliation_dashboard_router.post("/seed-demo")
def seed_demo():
    """Populate the in-memory store with realistic demo data for dashboard testing."""
    from feature.reconcile_engine.models.transaction import Transaction, TransactionType
    from feature.reconcile_engine.models.match_result import MatchResult, MatchStatus
    from feature.reconcile_engine.models.exception_report import ExceptionReport, IssueType
    from feature.reconcile_engine.models.ingestion_metadata import IngestionMetadata

    run_id = str(uuid4())
    store = _get_store()

    # ── Transactions ──
    bank_txns = [
        Transaction(id="b-001", date="2026-01-15", amount=-35.0,  description="Bank Service Fee",            source="bank", transaction_type=TransactionType.FEE_DEDUCTION),
        Transaction(id="b-002", date="2026-01-18", amount=-150000, description="Wire TFR - ABC Supplies",    source="bank", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="b-003", date="2026-01-20", amount=-8500,  description="Supplier Payment #4521",      source="bank", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="b-004", date="2026-01-12", amount=-24999.50, description="Office Rent Jan",          source="bank", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="b-005", date="2026-01-10", amount=320000, description="Customer Payment - XYZ Corp", source="bank", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="b-006", date="2026-01-22", amount=-5500,  description="Utility Bill",                source="bank", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="b-007", date="2026-01-08", amount=-12000, description="Insurance Premium Q1",        source="bank", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="b-008", date="2026-01-25", amount=-3200,  description="Office Supplies",             source="bank", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="b-009", date="2026-01-05", amount=-45000, description="Check #3392 - Rent Deposit",  source="bank", transaction_type=TransactionType.CHECK),
        Transaction(id="b-010", date="2026-01-28", amount=-1800,  description="Software License",            source="bank", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="b-011", date="2026-01-03", amount=85000,  description="Invoice #1001 Payment",       source="bank", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="b-012", date="2026-01-14", amount=-7200,  description="Marketing Agency Fee",        source="bank", transaction_type=TransactionType.ONLINE_TRANSFER),
    ]
    excel_txns = [
        Transaction(id="e-001", date="2026-01-18", amount=-150000, description="Wire Transfer ABC Supplies", source="excel", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="e-002", date="2026-01-17", amount=-8500,  description="Supplier Payment #4521",      source="excel", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="e-003", date="2026-01-12", amount=-25000, description="Office Rent January",         source="excel", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="e-004", date="2026-01-10", amount=320000, description="Customer Payment - XYZ Corp", source="excel", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="e-005", date="2026-01-22", amount=-5500,  description="Utility Bill",                source="excel", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="e-006", date="2026-01-08", amount=-12000, description="Insurance Premium Q1",        source="excel", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="e-007", date="2026-01-25", amount=-3200,  description="Office Supplies Co.",         source="excel", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="e-008", date="2026-01-28", amount=-1800,  description="Software License",            source="excel", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="e-009", date="2026-01-03", amount=85000,  description="Invoice #1001 Payment",       source="excel", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="e-010", date="2026-01-14", amount=-7200,  description="Marketing Agency",            source="excel", transaction_type=TransactionType.ONLINE_TRANSFER),
        Transaction(id="e-011", date="2026-01-30", amount=-2500,  description="Cleaning Service",            source="excel", transaction_type=TransactionType.OTHER),
    ]

    # ── Match results ──
    results = [
        MatchResult(id="mr-001", bank_tx=bank_txns[1],  excel_tx=excel_txns[0],  match_status=MatchStatus.MATCHED,    confidence=0.92, amount_difference=0),
        MatchResult(id="mr-002", bank_tx=bank_txns[2],  excel_tx=excel_txns[1],  match_status=MatchStatus.MATCHED,    confidence=0.85, date_offset_days=3),
        MatchResult(id="mr-003", bank_tx=bank_txns[3],  excel_tx=excel_txns[2],  match_status=MatchStatus.AMOUNT_DIFF, confidence=0.88, amount_difference=0.50),
        MatchResult(id="mr-004", bank_tx=bank_txns[4],  excel_tx=excel_txns[3],  match_status=MatchStatus.MATCHED,    confidence=1.0),
        MatchResult(id="mr-005", bank_tx=bank_txns[5],  excel_tx=excel_txns[4],  match_status=MatchStatus.MATCHED,    confidence=1.0),
        MatchResult(id="mr-006", bank_tx=bank_txns[6],  excel_tx=excel_txns[5],  match_status=MatchStatus.MATCHED,    confidence=1.0),
        MatchResult(id="mr-007", bank_tx=bank_txns[7],  excel_tx=excel_txns[6],  match_status=MatchStatus.MATCHED,    confidence=0.80),
        MatchResult(id="mr-008", bank_tx=bank_txns[9],  excel_tx=excel_txns[7],  match_status=MatchStatus.MATCHED,    confidence=1.0),
        MatchResult(id="mr-009", bank_tx=bank_txns[10], excel_tx=excel_txns[8],  match_status=MatchStatus.MATCHED,    confidence=1.0),
        MatchResult(id="mr-010", bank_tx=bank_txns[11], excel_tx=excel_txns[9],  match_status=MatchStatus.MATCHED,    confidence=0.78),
        # Unmatched
        MatchResult(id="mr-011", bank_tx=bank_txns[0],  excel_tx=None,           match_status=MatchStatus.UNMATCHED),
        MatchResult(id="mr-012", bank_tx=bank_txns[8],  excel_tx=None,           match_status=MatchStatus.UNMATCHED),
        MatchResult(id="mr-013", bank_tx=None,           excel_tx=excel_txns[10], match_status=MatchStatus.UNMATCHED),
    ]

    # ── Exceptions ──
    exceptions = [
        ExceptionReport(
            id="exc-001", transaction=bank_txns[0], issue_type=IssueType.FEE_OR_ROUNDING,
            explanation="Bank service fee of 35 THB appears in bank statement but not in the accounting ledger.",
            suggested_action="Auto-create fee entry in ledger",
            ai_fixable=True, match_result_id="mr-011", status="OPEN",
        ),
        ExceptionReport(
            id="exc-002", transaction=bank_txns[2], issue_type=IssueType.DELAYED_ENTRY,
            explanation="Payment recorded on Jan 17 in ledger but posted Jan 20 in bank — 3 day delay.",
            suggested_action="Adjust posting date in ledger to match bank",
            ai_fixable=True, match_result_id="mr-002", status="OPEN",
        ),
        ExceptionReport(
            id="exc-003", transaction=bank_txns[3], issue_type=IssueType.FEE_OR_ROUNDING,
            explanation="Rounding difference of 0.50 THB on office rent payment.",
            suggested_action="Auto-adjust rounding entry",
            ai_fixable=True, match_result_id="mr-003", status="OPEN",
        ),
        ExceptionReport(
            id="exc-004", transaction=bank_txns[8], issue_type=IssueType.MISSING_IN_EXCEL,
            explanation="Check #3392 for 45,000 THB issued but not recorded in the accounting spreadsheet.",
            suggested_action="Verify with accounting team and add manual entry",
            ai_fixable=False, match_result_id="mr-012", status="OPEN",
        ),
        ExceptionReport(
            id="exc-005", transaction=excel_txns[10], issue_type=IssueType.MISSING_IN_BANK,
            explanation="Cleaning service payment of 2,500 THB in spreadsheet but not found in bank statement.",
            suggested_action="Escalate to treasury for follow-up",
            ai_fixable=False, match_result_id="mr-013", status="OPEN",
        ),
        ExceptionReport(
            id="exc-006", transaction=bank_txns[7], issue_type=IssueType.DESCRIPTION_MISMATCH,
            explanation="Bank says 'Office Supplies' but ledger says 'Office Supplies Co.' — partial match.",
            suggested_action="Standardize vendor name and approve",
            ai_fixable=True, match_result_id="mr-007", status="OPEN",
        ),
        ExceptionReport(
            id="exc-007", transaction=bank_txns[11], issue_type=IssueType.DESCRIPTION_MISMATCH,
            explanation="Bank says 'Marketing Agency Fee' but ledger says 'Marketing Agency' — truncated.",
            suggested_action="Approve with name normalization rule",
            ai_fixable=True, match_result_id="mr-010", status="OPEN",
        ),
    ]

    metadata = [
        IngestionMetadata(file_id="f-001", file_name="bank_statement_jan2026.pdf",  source="bank",  row_count=12, transaction_count=12, extraction_duration_ms=1520),
        IngestionMetadata(file_id="f-002", file_name="accounting_ledger_jan2026.xlsx", source="excel", row_count=11, transaction_count=11, extraction_duration_ms=890),
    ]

    store.save_run(run_id, results, exceptions, metadata)

    return {
        "run_id": run_id,
        "result_count": len(results),
        "exception_count": len(exceptions),
    }
