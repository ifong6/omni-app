import Foundation

// FastAPI :8000 — /agent/reconciliation/*.
// reconcile_api.py (summary/exceptions/actions/seed-demo; runs are IN MEMORY —
// a backend restart wipes them → 404, clear `AppSettings.lastRunId`) and
// statement_upload_api.py (parse-statement / reconcile).

extension Endpoints {
    /// `POST /agent/reconciliation/seed-demo` — creates a demo run; save `runId` to `settings.lastRunId`.
    static func seedReconcileDemo() -> Endpoint<SeedDemoResponse> {
        Endpoint(service: .main, method: .post, path: "/agent/reconciliation/seed-demo")
    }

    /// `GET /agent/reconciliation/summary?run_id=`
    static func reconcileSummary(runId: String) -> Endpoint<ReconcileSummary> {
        Endpoint(service: .main, method: .get, path: "/agent/reconciliation/summary",
                 query: [URLQueryItem(name: "run_id", value: runId)])
    }

    /// `GET /agent/reconciliation/exceptions?run_id=&status=&issue_type=&ai_fixable=&limit=&offset=`
    static func reconcileExceptions(
        runId: String,
        status: ExceptionStatus? = nil,
        issueType: IssueType? = nil,
        aiFixable: Bool? = nil,
        limit: Int = 200,
        offset: Int = 0
    ) -> Endpoint<ExceptionListResponse> {
        var query = [
            URLQueryItem(name: "run_id", value: runId),
            URLQueryItem(name: "limit", value: String(limit)),
            URLQueryItem(name: "offset", value: String(offset)),
        ]
        if let status { query.append(URLQueryItem(name: "status", value: status.rawValue)) }
        if let issueType { query.append(URLQueryItem(name: "issue_type", value: issueType.rawValue)) }
        if let aiFixable { query.append(URLQueryItem(name: "ai_fixable", value: aiFixable ? "true" : "false")) }
        return Endpoint(service: .main, method: .get, path: "/agent/reconciliation/exceptions", query: query)
    }

    /// `GET /agent/reconciliation/exceptions/{id}`
    static func reconcileException(id: String) -> Endpoint<ReconcileException> {
        Endpoint(service: .main, method: .get,
                 path: "/agent/reconciliation/exceptions/\(segment(id))")
    }

    /// `GET /agent/reconciliation/exceptions/{id}/diff`
    static func reconcileExceptionDiff(id: String) -> Endpoint<ExceptionDiff> {
        Endpoint(service: .main, method: .get,
                 path: "/agent/reconciliation/exceptions/\(segment(id))/diff")
    }

    /// `POST /agent/reconciliation/exceptions/{id}/action` — APPROVE / REJECT / ESCALATE / REQUEST_DOCS.
    static func performExceptionAction(id: String, action: ExceptionAction, performedBy: String, reasoning: String = "") -> Endpoint<ExceptionActionResponse> {
        Endpoint(
            service: .main, method: .post,
            path: "/agent/reconciliation/exceptions/\(segment(id))/action",
            body: .json(ExceptionActionRequest(action: action, performedBy: performedBy, reasoning: reasoning))
        )
    }

    /// `POST /agent/reconciliation/exceptions/bulk-actions` → `{results: [{id, status: ok|error|skipped, new_status?, detail?}]}`.
    /// Always HTTP 200; per-item failures are in `results`. `aiFixableOnly: true` skips non-AI-fixable items.
    static func bulkExceptionAction(
        ids: [String],
        action: ExceptionAction,
        performedBy: String,
        reasoning: String = "",
        aiFixableOnly: Bool = false
    ) -> Endpoint<BulkExceptionActionResponse> {
        Endpoint(
            service: .main, method: .post,
            path: "/agent/reconciliation/exceptions/bulk-actions",
            body: .json(BulkExceptionActionRequest(
                exceptionIds: ids, action: action, performedBy: performedBy,
                reasoning: reasoning, aiFixableOnly: aiFixableOnly
            ))
        )
    }

    /// `GET /agent/reconciliation/todos?run_id=&limit=`
    static func reconcileTodos(runId: String, limit: Int = 10) -> Endpoint<[ReconcileTodo]> {
        Endpoint(service: .main, method: .get, path: "/agent/reconciliation/todos",
                 query: [URLQueryItem(name: "run_id", value: runId), URLQueryItem(name: "limit", value: String(limit))])
    }

    /// `GET /agent/reconciliation/audit-logs?run_id=&exception_id=`
    static func reconcileAuditLogs(runId: String, exceptionId: String? = nil, limit: Int = 50) -> Endpoint<AuditLogListResponse> {
        var query = [URLQueryItem(name: "run_id", value: runId), URLQueryItem(name: "limit", value: String(limit))]
        if let exceptionId { query.append(URLQueryItem(name: "exception_id", value: exceptionId)) }
        return Endpoint(service: .main, method: .get, path: "/agent/reconciliation/audit-logs", query: query)
    }

    /// `POST /agent/reconciliation/parse-statement` (multipart field `file`, .xlsx/.xls only).
    /// LLM-backed — allow a long timeout. 400 = bad extension, 422 = parse failure.
    static func parseStatement(fileName: String, data: Data) -> Endpoint<BankStatementExtraction> {
        var form = MultipartFormData()
        form.addFile(name: "file", fileName: fileName, mimeType: MultipartFormData.mimeType(forFileName: fileName), data: data)
        return Endpoint(service: .main, method: .post, path: "/agent/reconciliation/parse-statement",
                        body: .multipart(form), timeout: RequestTimeout.agent)
    }

    /// `POST /agent/reconciliation/reconcile` — body is the extraction from `parseStatement`.
    static func reconcileStatement(_ extraction: BankStatementExtraction) -> Endpoint<ReconciliationResult> {
        // lang: the rows' reasons and the summary come back in the app's language.
        Endpoint(service: .main, method: .post, path: "/agent/reconciliation/reconcile",
                 query: [URLQueryItem(name: "lang", value: AppLanguage.current.rawValue)],
                 body: .json(extraction), timeout: RequestTimeout.agent)
    }
}
