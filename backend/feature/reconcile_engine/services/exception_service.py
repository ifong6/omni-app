"""ExceptionService — manages exception lifecycle, state transitions, and audit logging."""

from datetime import datetime, timezone
from typing import List
from uuid import uuid4

from feature.reconcile_engine.interfaces.store import BaseReconcileStore
from feature.reconcile_engine.models.exception_report import ExceptionReport, IssueType
from feature.reconcile_engine.models.match_result import MatchResult
from feature.reconcile_engine.models.action import ExceptionStatus, VALID_TRANSITIONS
from feature.reconcile_engine.models.audit_log import AuditLog
from feature.reconcile_engine.utils.log import get_logger

log = get_logger("services.exception")


class InvalidTransitionError(Exception):
    def __init__(self, from_status: str, to_status: str):
        super().__init__(f"Invalid transition: {from_status} -> {to_status}")
        self.from_status = from_status
        self.to_status = to_status


# Map action strings to target statuses
_ACTION_TO_STATUS = {
    "APPROVE": ExceptionStatus.APPROVED,
    "REJECT": ExceptionStatus.REJECTED,
    "REQUEST_DOCS": ExceptionStatus.PENDING_DOCS,
    "ESCALATE": ExceptionStatus.ESCALATED,
}


class ExceptionService:
    def __init__(self, store: BaseReconcileStore):
        self._store = store

    def perform_action(
        self,
        exception_id: str,
        action: str,
        performed_by: str,
        reasoning: str = "",
    ) -> ExceptionReport:
        exc = self._store.get_exception_by_id(exception_id)
        if exc is None:
            raise ValueError(f"Exception not found: {exception_id}")

        target_status = _ACTION_TO_STATUS.get(action.upper())
        if target_status is None:
            raise ValueError(f"Unknown action: {action}")

        from_status = ExceptionStatus(exc.status)
        allowed = VALID_TRANSITIONS.get(from_status, set())
        if target_status not in allowed:
            raise InvalidTransitionError(exc.status, target_status.value)

        old_status = exc.status
        exc.status = target_status.value
        self._store.update_exception(exc)

        # Find run_id for this exception
        run_id = self._store._exception_to_run.get(exception_id, "")

        audit = AuditLog(
            id=str(uuid4()),
            exception_id=exception_id,
            action=action.upper(),
            from_status=old_status,
            to_status=target_status.value,
            performed_by=performed_by,
            performed_at=datetime.now(timezone.utc).isoformat(),
            reasoning=reasoning,
        )
        self._store.append_audit_log(run_id, audit)

        log.info(
            "Exception %s: %s -> %s (by %s)",
            exception_id, old_status, target_status.value, performed_by,
        )
        return exc

    def bulk_action(
        self,
        exception_ids: List[str],
        action: str,
        performed_by: str,
        reasoning: str = "",
        ai_fixable_only: bool = True,
    ) -> List[dict]:
        results = []
        for eid in exception_ids:
            try:
                exc = self._store.get_exception_by_id(eid)
                if exc is None:
                    results.append({"id": eid, "status": "error", "detail": "Not found"})
                    continue

                if ai_fixable_only and not exc.ai_fixable:
                    results.append({
                        "id": eid,
                        "status": "skipped",
                        "detail": "Not ai_fixable",
                    })
                    continue

                updated = self.perform_action(eid, action, performed_by, reasoning)
                results.append({
                    "id": eid,
                    "status": "ok",
                    "new_status": updated.status,
                })
            except (InvalidTransitionError, ValueError) as e:
                results.append({"id": eid, "status": "error", "detail": str(e)})

        return results

    @staticmethod
    def classify_ai_fixable(
        exception: ExceptionReport,
        match_result: MatchResult | None = None,
    ) -> bool:
        if exception.issue_type == IssueType.FEE_OR_ROUNDING:
            return True

        if exception.issue_type == IssueType.DUPLICATE_RECORD:
            return True

        if exception.issue_type == IssueType.DELAYED_ENTRY:
            if match_result and match_result.date_offset_days <= 3:
                return True

        return False
