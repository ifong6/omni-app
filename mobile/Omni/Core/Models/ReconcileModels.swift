import Foundation

// Reconciliation models. Source of truth:
//   backend/feature/reconcile_engine/core/reconcile_api.py       (/agent/reconciliation/*)
//   backend/feature/reconcile_engine/utils/api_models.py         (DTOs)
//   backend/feature/reconcile_engine/models/{action,diff_row,audit_log}.py
//   exception_report / transaction / match_result (shapes recovered from compiled .pyc)
//   backend/feature/reconcile_engine/core/statement_upload_api.py (parse-statement, reconcile)
//   models/statement_extraction.py, models/reconciliation_result.py

// MARK: - Seed demo  (POST /agent/reconciliation/seed-demo)

struct SeedDemoResponse: Decodable, Sendable {
    var runId: String
    var resultCount: Int
    var exceptionCount: Int

    enum CodingKeys: String, CodingKey {
        case runId = "run_id"
        case resultCount = "result_count"
        case exceptionCount = "exception_count"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        guard let runId = c.lenientString(.runId) else {
            throw DecodingError.keyNotFound(CodingKeys.runId, .init(codingPath: [], debugDescription: "run_id missing"))
        }
        self.runId = runId
        resultCount = c.lenientInt(.resultCount) ?? 0
        exceptionCount = c.lenientInt(.exceptionCount) ?? 0
    }
}

// MARK: - Summary  (GET /agent/reconciliation/summary?run_id=)

struct ReconcileSummary: Decodable, Hashable, Sendable {
    var runId: String
    var totalRecords: Int
    var matchedCount: Int
    var amountDiffCount: Int
    var unmatchedCount: Int
    /// 0…1 or 0…100 depending on backend — use `matchRatePercent`.
    var matchRate: Double
    var totalExceptions: Int
    var openExceptions: Int
    var resolvedExceptions: Int
    var resolutionRate: Double
    var aiFixableCount: Int
    /// issue_type raw value → count.
    var issueBreakdown: [String: Int]

    enum CodingKeys: String, CodingKey {
        case runId = "run_id"
        case totalRecords = "total_records"
        case matchedCount = "matched_count"
        case amountDiffCount = "amount_diff_count"
        case unmatchedCount = "unmatched_count"
        case matchRate = "match_rate"
        case totalExceptions = "total_exceptions"
        case openExceptions = "open_exceptions"
        case resolvedExceptions = "resolved_exceptions"
        case resolutionRate = "resolution_rate"
        case aiFixableCount = "ai_fixable_count"
        case issueBreakdown = "issue_breakdown"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        runId = c.lenientString(.runId) ?? ""
        totalRecords = c.lenientInt(.totalRecords) ?? 0
        matchedCount = c.lenientInt(.matchedCount) ?? 0
        amountDiffCount = c.lenientInt(.amountDiffCount) ?? 0
        unmatchedCount = c.lenientInt(.unmatchedCount) ?? 0
        matchRate = c.lenientDouble(.matchRate) ?? 0
        totalExceptions = c.lenientInt(.totalExceptions) ?? 0
        openExceptions = c.lenientInt(.openExceptions) ?? 0
        resolvedExceptions = c.lenientInt(.resolvedExceptions) ?? 0
        resolutionRate = c.lenientDouble(.resolutionRate) ?? 0
        aiFixableCount = c.lenientInt(.aiFixableCount) ?? 0
        var breakdown: [String: Int] = [:]
        for (key, value) in c.json(.issueBreakdown)?.objectValue ?? [:] {
            if let n = value.intValue { breakdown[key] = n }
        }
        issueBreakdown = breakdown
    }

    /// Normalizes a 0…1 or 0…100 rate to 0…100.
    static func percent(_ rate: Double) -> Double { rate <= 1 ? rate * 100 : rate }
    var matchRatePercent: Double { Self.percent(matchRate) }
    var resolutionRatePercent: Double { Self.percent(resolutionRate) }
}

// MARK: - Exceptions

/// Canonical transaction attached to an exception (`models/transaction.py`).
struct ReconcileTransaction: Codable, Hashable, Sendable {
    var id: String?
    /// "YYYY-MM-DD"
    var date: String?
    /// Positive = credit, negative = debit.
    var amount: Double
    var description: String?
    /// "bank" | "excel"
    var source: String?
    var transactionType: String?
    var counterparty: String?
    var category: String?
    var remarks: String?

    enum CodingKeys: String, CodingKey {
        case id, date, amount, description, source
        case transactionType = "transaction_type"
        case counterparty, category, remarks
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = c.lenientString(.id)
        date = c.lenientString(.date)
        amount = c.lenientDouble(.amount) ?? 0
        description = c.lenientString(.description)
        source = c.lenientString(.source)
        transactionType = c.lenientString(.transactionType)
        counterparty = c.lenientString(.counterparty)
        category = c.lenientString(.category)
        remarks = c.lenientString(.remarks)
    }
}

/// `ExceptionReport` — one discrepancy (GET /exceptions, /exceptions/{id}).
struct ReconcileException: Codable, Hashable, Sendable, Identifiable {
    var id: String
    var transaction: ReconcileTransaction?
    var issueType: IssueType
    var explanation: String
    var suggestedAction: String?
    var auditAction: String?
    var auditReasoning: String?
    var auditedBy: String?
    var auditedAt: String?
    var status: ExceptionStatus
    var aiFixable: Bool
    var matchResultId: String?

    enum CodingKeys: String, CodingKey {
        case id, transaction
        case issueType = "issue_type"
        case explanation
        case suggestedAction = "suggested_action"
        case auditAction = "audit_action"
        case auditReasoning = "audit_reasoning"
        case auditedBy = "audited_by"
        case auditedAt = "audited_at"
        case status
        case aiFixable = "ai_fixable"
        case matchResultId = "match_result_id"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = c.lenientString(.id) ?? UUID().uuidString
        transaction = c.lenient(ReconcileTransaction.self, .transaction)
        issueType = IssueType(rawValue: c.lenientString(.issueType) ?? "")
        explanation = c.lenientString(.explanation) ?? ""
        suggestedAction = c.lenientString(.suggestedAction)
        auditAction = c.lenientString(.auditAction)
        auditReasoning = c.lenientString(.auditReasoning)
        auditedBy = c.lenientString(.auditedBy)
        auditedAt = c.lenientString(.auditedAt)
        status = ExceptionStatus(rawValue: c.lenientString(.status) ?? "OPEN")
        aiFixable = c.lenientBool(.aiFixable) ?? false
        matchResultId = c.lenientString(.matchResultId)
    }
}

/// GET /agent/reconciliation/exceptions → `{items, total}`.
struct ExceptionListResponse: Decodable, Sendable {
    var items: [ReconcileException]
    var total: Int

    enum CodingKeys: String, CodingKey { case items, total }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        items = c.lenientArray(ReconcileException.self, .items)
        total = c.lenientInt(.total) ?? items.count
    }
}

/// One field comparison in a diff.
struct FieldDiff: Codable, Hashable, Sendable, Identifiable {
    var fieldName: String
    var bankValue: String
    var excelValue: String
    var status: FieldMatchStatus
    var note: String

    var id: String { fieldName }

    enum CodingKeys: String, CodingKey {
        case fieldName = "field_name"
        case bankValue = "bank_value"
        case excelValue = "excel_value"
        case status, note
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        fieldName = c.lenientString(.fieldName) ?? ""
        bankValue = c.lenientString(.bankValue) ?? ""
        excelValue = c.lenientString(.excelValue) ?? ""
        status = FieldMatchStatus(rawValue: c.lenientString(.status) ?? "MISSING")
        note = c.lenientString(.note) ?? ""
    }
}

/// GET /agent/reconciliation/exceptions/{id}/diff → `DiffRow`.
struct ExceptionDiff: Codable, Hashable, Sendable {
    var exceptionId: String
    var matchResultId: String
    var fields: [FieldDiff]
    var overallStatus: FieldMatchStatus

    enum CodingKeys: String, CodingKey {
        case exceptionId = "exception_id"
        case matchResultId = "match_result_id"
        case fields
        case overallStatus = "overall_status"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        exceptionId = c.lenientString(.exceptionId) ?? ""
        matchResultId = c.lenientString(.matchResultId) ?? ""
        fields = c.lenientArray(FieldDiff.self, .fields)
        overallStatus = FieldMatchStatus(rawValue: c.lenientString(.overallStatus) ?? "MISSING")
    }
}

/// POST /agent/reconciliation/exceptions/{id}/action body.
struct ExceptionActionRequest: Encodable, Sendable {
    var action: ExceptionAction
    /// Who performed it (use `env.currentUserId` or email).
    var performedBy: String
    /// Optional note.
    var reasoning: String

    enum CodingKeys: String, CodingKey {
        case action
        case performedBy = "performed_by"
        case reasoning
    }
}

/// Action response. Invalid transition → HTTP 422, unknown id → 404 (`APIError.http`).
struct ExceptionActionResponse: Decodable, Sendable {
    var exceptionId: String
    var newStatus: ExceptionStatus
    var action: String

    enum CodingKeys: String, CodingKey {
        case exceptionId = "exception_id"
        case newStatus = "new_status"
        case action
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        exceptionId = c.lenientString(.exceptionId) ?? ""
        newStatus = ExceptionStatus(rawValue: c.lenientString(.newStatus) ?? "")
        action = c.lenientString(.action) ?? ""
    }
}

/// GET /agent/reconciliation/todos → `[TodoItem]`.
struct ReconcileTodo: Decodable, Hashable, Sendable, Identifiable {
    var exceptionId: String
    var issueType: IssueType
    var description: String
    var aiFixable: Bool
    var transactionDate: String
    var transactionAmount: Double

    var id: String { exceptionId }

    enum CodingKeys: String, CodingKey {
        case exceptionId = "exception_id"
        case issueType = "issue_type"
        case description
        case aiFixable = "ai_fixable"
        case transactionDate = "transaction_date"
        case transactionAmount = "transaction_amount"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        exceptionId = c.lenientString(.exceptionId) ?? ""
        issueType = IssueType(rawValue: c.lenientString(.issueType) ?? "")
        description = c.lenientString(.description) ?? ""
        aiFixable = c.lenientBool(.aiFixable) ?? false
        transactionDate = c.lenientString(.transactionDate) ?? ""
        transactionAmount = c.lenientDouble(.transactionAmount) ?? 0
    }
}

/// GET /agent/reconciliation/audit-logs → `{items: [AuditLog]}`.
struct AuditLogListResponse: Decodable, Sendable {
    var items: [AuditLogEntry]

    enum CodingKeys: String, CodingKey { case items }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        items = c.lenientArray(AuditLogEntry.self, .items)
    }
}

struct AuditLogEntry: Decodable, Hashable, Sendable, Identifiable {
    var id: String
    var exceptionId: String
    var action: String
    var fromStatus: ExceptionStatus
    var toStatus: ExceptionStatus
    var performedBy: String
    var performedAt: String
    var reasoning: String

    enum CodingKeys: String, CodingKey {
        case id
        case exceptionId = "exception_id"
        case action
        case fromStatus = "from_status"
        case toStatus = "to_status"
        case performedBy = "performed_by"
        case performedAt = "performed_at"
        case reasoning
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = c.lenientString(.id)?.nonEmpty ?? UUID().uuidString
        exceptionId = c.lenientString(.exceptionId) ?? ""
        action = c.lenientString(.action) ?? ""
        fromStatus = ExceptionStatus(rawValue: c.lenientString(.fromStatus) ?? "")
        toStatus = ExceptionStatus(rawValue: c.lenientString(.toStatus) ?? "")
        performedBy = c.lenientString(.performedBy) ?? ""
        performedAt = c.lenientString(.performedAt) ?? ""
        reasoning = c.lenientString(.reasoning) ?? ""
    }

    var performedDate: Date? { Formatters.parseDate(performedAt) }
}

// MARK: - Statement upload  (POST parse-statement → BankStatementExtraction → POST reconcile)

/// Output of `POST /agent/reconciliation/parse-statement` (multipart `file`, .xlsx/.xls).
/// Send it back unchanged as the body of `POST /agent/reconciliation/reconcile`.
struct BankStatementExtraction: Codable, Hashable, Sendable {
    var bankName: String?
    var clientName: String?
    var accountNumber: String?
    var currency: String?
    /// Statement period ("YYYY-MM-DD"), sent back unchanged so the backend knows
    /// which receipts fall inside the statement.
    var periodStart: String?
    var periodEnd: String?
    var transactions: [StatementTransaction]

    enum CodingKeys: String, CodingKey {
        case bankName = "bank_name"
        case clientName = "client_name"
        case accountNumber = "account_number"
        case periodStart = "period_start"
        case periodEnd = "period_end"
        case currency, transactions
    }

    init(bankName: String? = nil, clientName: String? = nil, accountNumber: String? = nil, currency: String? = nil, transactions: [StatementTransaction] = []) {
        self.bankName = bankName
        self.clientName = clientName
        self.accountNumber = accountNumber
        self.currency = currency
        self.transactions = transactions
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        bankName = c.lenientString(.bankName)
        clientName = c.lenientString(.clientName)
        accountNumber = c.lenientString(.accountNumber)
        currency = c.lenientString(.currency)
        periodStart = c.lenientString(.periodStart)
        periodEnd = c.lenientString(.periodEnd)
        transactions = c.lenientArray(StatementTransaction.self, .transactions)
    }
}

struct StatementTransaction: Codable, Hashable, Sendable {
    /// "YYYY-MM-DD" (required by the backend).
    var date: String
    var type: String?
    var counterpartyName: String?
    var counterpartyAccount: String?
    var withdrawal: Double
    var deposit: Double
    var balance: Double?
    var remarks: String?

    enum CodingKeys: String, CodingKey {
        case date, type
        case counterpartyName = "counterparty_name"
        case counterpartyAccount = "counterparty_account"
        case withdrawal, deposit, balance, remarks
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        date = c.lenientString(.date) ?? ""
        type = c.lenientString(.type)
        counterpartyName = c.lenientString(.counterpartyName)
        counterpartyAccount = c.lenientString(.counterpartyAccount)
        withdrawal = c.lenientDouble(.withdrawal) ?? 0
        deposit = c.lenientDouble(.deposit) ?? 0
        balance = c.lenientDouble(.balance)
        remarks = c.lenientString(.remarks)
    }

    /// Signed amount: deposit positive, withdrawal negative.
    var netAmount: Double { deposit - withdrawal }
}

/// Output of `POST /agent/reconciliation/reconcile`.
struct ReconciliationResult: Decodable, Hashable, Sendable {
    var totalRows: Int
    var clearedCount: Int
    var reviewCount: Int
    var invoicesScanned: Int
    var receiptsScanned: Int
    var matches: [TransactionMatch]
    /// Invoices sent and still owed at the end of the statement (oldest first).
    var outstandingInvoices: [OutstandingInvoice]
    var owedTotal: Double
    /// Receipts issued in the period whose money isn't in the bank yet.
    var receiptsNotBanked: [UnbankedReceipt]
    /// Vendor bills (應付) still unpaid at the end of the statement.
    var unpaidVendorBills: [UnpaidVendorBill] = []
    var unpaidVendorTotal: Double = 0
    /// LLM-phrased summary sentence(s).
    var narrative: String

    enum CodingKeys: String, CodingKey {
        case totalRows = "total_rows"
        case clearedCount = "cleared_count"
        case reviewCount = "review_count"
        case invoicesScanned = "invoices_scanned"
        case receiptsScanned = "receipts_scanned"
        case outstandingInvoices = "outstanding_invoices"
        case owedTotal = "owed_total"
        case receiptsNotBanked = "receipts_not_banked"
        case unpaidVendorBills = "unpaid_vendor_bills"
        case unpaidVendorTotal = "unpaid_vendor_total"
        case matches, narrative
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        totalRows = c.lenientInt(.totalRows) ?? 0
        clearedCount = c.lenientInt(.clearedCount) ?? 0
        reviewCount = c.lenientInt(.reviewCount) ?? 0
        invoicesScanned = c.lenientInt(.invoicesScanned) ?? 0
        receiptsScanned = c.lenientInt(.receiptsScanned) ?? 0
        matches = c.lenientArray(TransactionMatch.self, .matches)
        outstandingInvoices = c.lenientArray(OutstandingInvoice.self, .outstandingInvoices)
        owedTotal = c.lenientDouble(.owedTotal) ?? 0
        receiptsNotBanked = c.lenientArray(UnbankedReceipt.self, .receiptsNotBanked)
        unpaidVendorBills = c.lenientArray(UnpaidVendorBill.self, .unpaidVendorBills)
        unpaidVendorTotal = c.lenientDouble(.unpaidVendorTotal) ?? 0
        narrative = c.lenientString(.narrative) ?? ""
    }
}

/// An invoice still owed by the client (reconciliation_result.py `OutstandingInvoice`).
struct OutstandingInvoice: Decodable, Hashable, Sendable, Identifiable {
    var invNo: String
    var clientName: String?
    var projectName: String?
    var dateIssued: String?
    var totalAmount: Double
    var owedAmount: Double
    var daysOutstanding: Int

    var id: String { invNo }

    enum CodingKeys: String, CodingKey {
        case invNo = "inv_no"
        case clientName = "client_name"
        case projectName = "project_name"
        case dateIssued = "date_issued"
        case totalAmount = "total_amount"
        case owedAmount = "owed_amount"
        case daysOutstanding = "days_outstanding"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        invNo = c.lenientString(.invNo) ?? ""
        clientName = c.lenientString(.clientName)
        projectName = c.lenientString(.projectName)
        dateIssued = c.lenientString(.dateIssued)
        totalAmount = c.lenientDouble(.totalAmount) ?? 0
        owedAmount = c.lenientDouble(.owedAmount) ?? 0
        daysOutstanding = c.lenientInt(.daysOutstanding) ?? 0
    }
}

/// A vendor bill not fully paid by the statement's end (reconciliation_result.py `UnpaidVendorBill`).
struct UnpaidVendorBill: Decodable, Hashable, Sendable, Identifiable {
    var payNo: String
    var jobNo: String?
    var vendorName: String?
    var description: String?
    var dueDate: String?
    var amount: Double
    var balance: Double
    var daysOverdue: Int

    var id: String { payNo }

    enum CodingKeys: String, CodingKey {
        case payNo = "pay_no"
        case jobNo = "job_no"
        case vendorName = "vendor_name"
        case description
        case dueDate = "due_date"
        case amount, balance
        case daysOverdue = "days_overdue"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        payNo = c.lenientString(.payNo) ?? ""
        jobNo = c.lenientString(.jobNo)
        vendorName = c.lenientString(.vendorName)
        description = c.lenientString(.description)
        dueDate = c.lenientString(.dueDate)
        amount = c.lenientDouble(.amount) ?? 0
        balance = c.lenientDouble(.balance) ?? 0
        daysOverdue = c.lenientInt(.daysOverdue) ?? 0
    }
}

/// A receipt issued whose money isn't in the bank (reconciliation_result.py `UnbankedReceipt`).
struct UnbankedReceipt: Decodable, Hashable, Sendable, Identifiable {
    var recNo: String
    var invNo: String?
    var clientName: String?
    var date: String?
    var amount: Double
    /// Cheque no. / 轉賬 / 跨行轉賬.
    var method: String?

    var id: String { recNo }

    enum CodingKeys: String, CodingKey {
        case recNo = "rec_no"
        case invNo = "inv_no"
        case clientName = "client_name"
        case date, amount, method
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        recNo = c.lenientString(.recNo) ?? ""
        invNo = c.lenientString(.invNo)
        clientName = c.lenientString(.clientName)
        date = c.lenientString(.date)
        amount = c.lenientDouble(.amount) ?? 0
        method = c.lenientString(.method)
    }
}

struct TransactionMatch: Decodable, Hashable, Sendable, Identifiable {
    var date: String
    var amount: Double
    /// "in" | "out"
    var direction: String
    var counterpartyName: String?
    var category: MatchCategory
    var reason: String
    var matchedInvoiceNos: [String]
    /// Vendor bills (AP-…) a withdrawal paid or seems to pay.
    var matchedPayableNos: [String] = []

    var id: String { "\(date)|\(amount)|\(direction)|\(counterpartyName ?? "")|\(reason)" }
    var isIncoming: Bool { direction.lowercased() == "in" }

    enum CodingKeys: String, CodingKey {
        case date, amount, direction
        case counterpartyName = "counterparty_name"
        case category, reason
        case matchedInvoiceNos = "matched_invoice_nos"
        case matchedPayableNos = "matched_payable_nos"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        date = c.lenientString(.date) ?? ""
        amount = c.lenientDouble(.amount) ?? 0
        direction = c.lenientString(.direction) ?? "in"
        counterpartyName = c.lenientString(.counterpartyName)
        category = MatchCategory(rawValue: c.lenientString(.category) ?? "")
        reason = c.lenientString(.reason) ?? ""
        matchedInvoiceNos = c.lenientArray(String.self, .matchedInvoiceNos)
        matchedPayableNos = c.lenientArray(String.self, .matchedPayableNos)
    }
}

// MARK: - Bulk actions

/// `POST /agent/reconciliation/exceptions/bulk-actions` body.
/// NOTE: the backend defaults `ai_fixable_only` to TRUE; it is always sent explicitly.
struct BulkExceptionActionRequest: Encodable, Sendable {
    var exceptionIds: [String]
    var action: ExceptionAction
    var performedBy: String
    var reasoning: String
    var aiFixableOnly: Bool

    enum CodingKeys: String, CodingKey {
        case exceptionIds = "exception_ids"
        case action
        case performedBy = "performed_by"
        case reasoning
        case aiFixableOnly = "ai_fixable_only"
    }
}

struct BulkExceptionActionResult: Decodable, Sendable, Hashable {
    var id: String
    /// "ok" | "error" | "skipped"
    var status: String
    var newStatus: ExceptionStatus?
    var detail: String?

    var isOK: Bool { status.lowercased() == "ok" }

    enum CodingKeys: String, CodingKey {
        case id, status
        case newStatus = "new_status"
        case detail
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = c.lenientString(.id) ?? ""
        status = c.lenientString(.status) ?? "error"
        newStatus = c.lenientString(.newStatus).map { ExceptionStatus(rawValue: $0) }
        detail = c.lenientString(.detail)
    }
}

struct BulkExceptionActionResponse: Decodable, Sendable {
    var results: [BulkExceptionActionResult]

    enum CodingKeys: String, CodingKey { case results }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        results = c.lenientArray(BulkExceptionActionResult.self, .results)
    }
}
