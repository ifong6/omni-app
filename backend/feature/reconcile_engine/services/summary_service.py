"""SummaryService — computes workspace KPIs and action-item todos."""

from typing import List

from feature.reconcile_engine.interfaces.store import BaseReconcileStore
from feature.reconcile_engine.models.match_result import MatchStatus
from feature.reconcile_engine.models.exception_report import IssueType
from feature.reconcile_engine.utils.log import get_logger

log = get_logger("services.summary")

# Priority order for todos — higher-priority issues first
_ISSUE_PRIORITY = {
    IssueType.MISSING_IN_EXCEL: 0,
    IssueType.MISSING_IN_BANK: 1,
    IssueType.DUPLICATE_RECORD: 2,
    IssueType.DESCRIPTION_MISMATCH: 3,
    IssueType.FEE_OR_ROUNDING: 4,
    IssueType.DELAYED_ENTRY: 5,
}


class SummaryService:
    def __init__(self, store: BaseReconcileStore):
        self._store = store

    def get_workspace_summary(self, run_id: str) -> dict:
        results = self._store.get_results(run_id)
        exceptions = self._store.get_exceptions(run_id, limit=10_000)

        total = len(results)
        matched = sum(1 for r in results if r.match_status == MatchStatus.MATCHED)
        amount_diff = sum(1 for r in results if r.match_status == MatchStatus.AMOUNT_DIFF)
        unmatched = sum(1 for r in results if r.match_status == MatchStatus.UNMATCHED)

        match_rate = (matched / total * 100) if total else 0.0

        total_exceptions = len(exceptions)
        open_exceptions = sum(1 for e in exceptions if e.status == "OPEN")
        resolved = total_exceptions - open_exceptions
        resolution_rate = (resolved / total_exceptions * 100) if total_exceptions else 0.0

        ai_fixable_count = sum(1 for e in exceptions if e.ai_fixable)

        issue_breakdown = {}
        for e in exceptions:
            key = e.issue_type.value
            issue_breakdown[key] = issue_breakdown.get(key, 0) + 1

        return {
            "run_id": run_id,
            "total_records": total,
            "matched_count": matched,
            "amount_diff_count": amount_diff,
            "unmatched_count": unmatched,
            "match_rate": round(match_rate, 2),
            "total_exceptions": total_exceptions,
            "open_exceptions": open_exceptions,
            "resolved_exceptions": resolved,
            "resolution_rate": round(resolution_rate, 2),
            "ai_fixable_count": ai_fixable_count,
            "issue_breakdown": issue_breakdown,
        }

    def get_todos(self, run_id: str, limit: int = 10) -> List[dict]:
        exceptions = self._store.get_exceptions(
            run_id, status="OPEN", limit=10_000,
        )

        # Sort by priority
        exceptions.sort(
            key=lambda e: _ISSUE_PRIORITY.get(e.issue_type, 99),
        )

        todos = []
        for e in exceptions[:limit]:
            todos.append({
                "exception_id": e.id,
                "issue_type": e.issue_type.value,
                "description": e.explanation or e.suggested_action,
                "ai_fixable": e.ai_fixable,
                "transaction_date": e.transaction.date,
                "transaction_amount": e.transaction.amount,
            })
        return todos
