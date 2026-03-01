"""DiffService — builds field-level diffs between bank and excel transactions."""

from typing import Optional

from feature.reconcile_engine.interfaces.store import BaseReconcileStore
from feature.reconcile_engine.models.diff_row import DiffRow, FieldDiff, FieldStatus
from feature.reconcile_engine.models.match_result import MatchResult
from feature.reconcile_engine.models.transaction import Transaction
from feature.reconcile_engine.utils.log import get_logger

log = get_logger("services.diff")

_COMPARE_FIELDS = ["date", "amount", "description", "counterparty", "category", "transaction_type"]


class DiffService:
    def __init__(self, store: BaseReconcileStore):
        self._store = store

    def build_diff(self, exception_id: str) -> Optional[DiffRow]:
        exc = self._store.get_exception_by_id(exception_id)
        if exc is None:
            return None

        match_result = self._find_match_result(exc.match_result_id)
        if match_result is None:
            return DiffRow(
                exception_id=exception_id,
                fields=[],
                overall_status=FieldStatus.MISSING,
            )

        bank_tx = match_result.bank_tx
        excel_tx = match_result.excel_tx

        fields = []
        for field in _COMPARE_FIELDS:
            fd = self._compare_field(field, bank_tx, excel_tx)
            fields.append(fd)

        overall = self._compute_overall(fields)

        return DiffRow(
            exception_id=exception_id,
            match_result_id=exc.match_result_id,
            fields=fields,
            overall_status=overall,
        )

    def _find_match_result(self, match_result_id: str) -> Optional[MatchResult]:
        if not match_result_id:
            return None

        for run_id in self._store.get_run_ids():
            for r in self._store.get_results(run_id):
                if r.id == match_result_id:
                    return r
        return None

    @staticmethod
    def _compare_field(
        field: str,
        bank_tx: Optional[Transaction],
        excel_tx: Optional[Transaction],
    ) -> FieldDiff:
        bank_val = str(getattr(bank_tx, field, "")) if bank_tx else ""
        excel_val = str(getattr(excel_tx, field, "")) if excel_tx else ""

        if not bank_tx or not bank_val:
            status = FieldStatus.MISSING
            note = "Missing in bank"
        elif not excel_tx or not excel_val:
            status = FieldStatus.MISSING
            note = "Missing in excel"
        elif bank_val == excel_val:
            status = FieldStatus.MATCH
            note = ""
        elif field == "amount":
            try:
                diff = abs(float(bank_val) - float(excel_val))
                status = FieldStatus.PARTIAL if diff < 50 else FieldStatus.MISMATCH
                note = f"Difference: {diff:.2f}"
            except ValueError:
                status = FieldStatus.MISMATCH
                note = "Cannot compare amounts"
        elif field == "description" and (
            bank_val.lower() in excel_val.lower()
            or excel_val.lower() in bank_val.lower()
        ):
            status = FieldStatus.PARTIAL
            note = "Partial description match"
        else:
            status = FieldStatus.MISMATCH
            note = ""

        return FieldDiff(
            field_name=field,
            bank_value=bank_val,
            excel_value=excel_val,
            status=status,
            note=note,
        )

    @staticmethod
    def _compute_overall(fields: list[FieldDiff]) -> FieldStatus:
        statuses = {f.status for f in fields}
        if statuses == {FieldStatus.MATCH}:
            return FieldStatus.MATCH
        if FieldStatus.MISMATCH in statuses:
            return FieldStatus.MISMATCH
        if FieldStatus.MISSING in statuses:
            return FieldStatus.MISSING
        return FieldStatus.PARTIAL
