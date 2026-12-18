"""
Bank statement upload/parsing endpoint.

Router: /agent/reconciliation

Kept in its own module, independent of `reconcile_api.py`'s router — that file's
`get_reconcile_store()` import chain currently fails at load time (its `MatchResult`/
`ExceptionReport` model files are missing, pre-existing and unrelated to this feature),
which would otherwise make this endpoint unreachable too.
"""

from fastapi import APIRouter, File, HTTPException, UploadFile

from feature.reconcile_engine.models.statement_extraction import BankStatementExtraction
from feature.reconcile_engine.models.reconciliation_result import ReconciliationResult
from feature.reconcile_engine.services.statement_parser_service import IMAGE_EXTENSIONS, parse_bank_statement
from feature.reconcile_engine.services.statement_matcher_service import match_transactions

statement_upload_router = APIRouter(prefix="/agent/reconciliation")

STATEMENT_EXTENSIONS = (".xlsx", ".xls") + IMAGE_EXTENSIONS   # Excel statement, or a photo of the bankbook


@statement_upload_router.post("/parse-statement", response_model=BankStatementExtraction)
async def parse_statement(file: UploadFile = File(...)):
    filename = file.filename or ""
    if not filename.lower().endswith(STATEMENT_EXTENSIONS):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Accepted: {', '.join(STATEMENT_EXTENSIONS)}",
        )

    contents = await file.read()
    try:
        return await parse_bank_statement(contents, filename)
    except Exception as e:
        raise HTTPException(
            status_code=422,
            detail=f"Could not parse statement: {e}",
        )


@statement_upload_router.post("/reconcile", response_model=ReconciliationResult)
async def reconcile_statement(extraction: BankStatementExtraction, lang: str = "en"):
    try:
        return await match_transactions(extraction, lang)
    except Exception as e:
        raise HTTPException(
            status_code=422,
            detail=f"Could not reconcile statement: {e}",
        )
