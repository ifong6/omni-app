"""BaseReconcileStore — abstract interface for reconciliation data persistence."""

from abc import ABC, abstractmethod
from typing import List, Optional

from feature.reconcile_engine.models.match_result import MatchResult
from feature.reconcile_engine.models.exception_report import ExceptionReport
from feature.reconcile_engine.models.audit_log import AuditLog
from feature.reconcile_engine.models.ingestion_metadata import IngestionMetadata


class BaseReconcileStore(ABC):
    @abstractmethod
    def save_run(
        self,
        run_id: str,
        results: List[MatchResult],
        exceptions: List[ExceptionReport],
        metadata_list: List[IngestionMetadata],
    ) -> None:
        ...

    @abstractmethod
    def get_run_ids(self) -> List[str]:
        ...

    @abstractmethod
    def get_results(self, run_id: str) -> List[MatchResult]:
        ...

    @abstractmethod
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
        ...

    @abstractmethod
    def get_exception_by_id(self, exception_id: str) -> Optional[ExceptionReport]:
        ...

    @abstractmethod
    def update_exception(self, exception: ExceptionReport) -> None:
        ...

    @abstractmethod
    def append_audit_log(self, run_id: str, log: AuditLog) -> None:
        ...

    @abstractmethod
    def get_audit_logs(
        self,
        run_id: str,
        *,
        exception_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[AuditLog]:
        ...

    @abstractmethod
    def get_ingestion_metadata(self, run_id: str) -> List[IngestionMetadata]:
        ...
