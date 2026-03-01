"""MemoryReconcileStore — dict-based in-memory implementation of BaseReconcileStore."""

from functools import lru_cache
from typing import Dict, List, Optional

from feature.reconcile_engine.interfaces.store import BaseReconcileStore
from feature.reconcile_engine.models.match_result import MatchResult
from feature.reconcile_engine.models.exception_report import ExceptionReport
from feature.reconcile_engine.models.audit_log import AuditLog
from feature.reconcile_engine.models.ingestion_metadata import IngestionMetadata


class MemoryReconcileStore(BaseReconcileStore):
    def __init__(self) -> None:
        self._results: Dict[str, List[MatchResult]] = {}
        self._exceptions: Dict[str, List[ExceptionReport]] = {}
        self._exception_index: Dict[str, ExceptionReport] = {}
        self._exception_to_run: Dict[str, str] = {}
        self._audit_logs: Dict[str, List[AuditLog]] = {}
        self._metadata: Dict[str, List[IngestionMetadata]] = {}

    def save_run(
        self,
        run_id: str,
        results: List[MatchResult],
        exceptions: List[ExceptionReport],
        metadata_list: List[IngestionMetadata],
    ) -> None:
        self._results[run_id] = results
        self._exceptions[run_id] = exceptions
        self._audit_logs.setdefault(run_id, [])
        self._metadata[run_id] = metadata_list

        for exc in exceptions:
            self._exception_index[exc.id] = exc
            self._exception_to_run[exc.id] = run_id

    def get_run_ids(self) -> List[str]:
        return list(self._results.keys())

    def get_results(self, run_id: str) -> List[MatchResult]:
        return self._results.get(run_id, [])

    def get_exceptions(
        self,
        run_id: str,
        *,
        status: Optional[str] = None,
        issue_type: Optional[str] = None,
        ai_fixable: Optional[bool] = None,
        sort_by: str = "id",
        sort_dir: str = "asc",
        limit: int = 50,
        offset: int = 0,
    ) -> List[ExceptionReport]:
        items = list(self._exceptions.get(run_id, []))

        if status is not None:
            items = [e for e in items if e.status == status]
        if issue_type is not None:
            items = [e for e in items if e.issue_type.value == issue_type]
        if ai_fixable is not None:
            items = [e for e in items if e.ai_fixable == ai_fixable]

        reverse = sort_dir.lower() == "desc"
        items.sort(key=lambda e: getattr(e, sort_by, ""), reverse=reverse)

        return items[offset : offset + limit]

    def get_exception_by_id(self, exception_id: str) -> Optional[ExceptionReport]:
        return self._exception_index.get(exception_id)

    def update_exception(self, exception: ExceptionReport) -> None:
        self._exception_index[exception.id] = exception

        run_id = self._exception_to_run.get(exception.id)
        if run_id and run_id in self._exceptions:
            for i, exc in enumerate(self._exceptions[run_id]):
                if exc.id == exception.id:
                    self._exceptions[run_id][i] = exception
                    break

    def append_audit_log(self, run_id: str, log: AuditLog) -> None:
        self._audit_logs.setdefault(run_id, []).append(log)

    def get_audit_logs(
        self,
        run_id: str,
        *,
        exception_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[AuditLog]:
        logs = list(self._audit_logs.get(run_id, []))

        if exception_id is not None:
            logs = [lg for lg in logs if lg.exception_id == exception_id]

        return logs[offset : offset + limit]

    def get_ingestion_metadata(self, run_id: str) -> List[IngestionMetadata]:
        return self._metadata.get(run_id, [])


@lru_cache(maxsize=1)
def get_reconcile_store() -> MemoryReconcileStore:
    return MemoryReconcileStore()
