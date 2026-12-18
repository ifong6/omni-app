import Foundation

// Dashboard models. Source of truth: backend/api/services/dashboard_service.py
// (+ storage/tinydb_quotation_store.distinct_quotations, quotation_status_service).
// All decoders are lenient: missing/mistyped fields fall back to nil / 0 / [].

// MARK: - Jobs list  (GET /agent/dashboard/jobs → {"jobs": [...]})

struct DashboardJobsResponse: Decodable, Sendable {
    var jobs: [DashboardJob]

    enum CodingKeys: String, CodingKey { case jobs }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        jobs = c.lenientArray(DashboardJob.self, .jobs)
    }
}

/// One row of the jobs list (`_to_dashboard_row`).
struct DashboardJob: Codable, Hashable, Sendable, Identifiable {
    /// Job UUID — use for `/dashboard/jobs/{id}` and `router.openJob(id:)`.
    var id: String
    /// Human job number, e.g. "JCP-26-01-1".
    var jobNo: String?
    var client: String?
    /// Job title (backend field `project`).
    var project: String?
    /// Job type id from omni-staged.yaml job_types ("DESIGN", "INSPECTION"); nil on older servers.
    var jobType: String?
    var status: JobStatus
    /// ISO timestamp without timezone, e.g. "2026-10-11T17:27:00.048227". Use `createdDate`.
    var dateCreated: String?
    var progress: JobProgress
    /// The job's money columns (應收 / 應付 / 未付 …) — the jobs list's vendor filters read 應付 / 未付.
    var ledger: JobLedger?

    enum CodingKeys: String, CodingKey {
        case id
        case jobNo = "job_no"
        case client, project, status
        case jobType = "job_type"
        case dateCreated = "date_created"
        case progress, ledger
    }

    init(id: String, jobNo: String?, client: String?, project: String?, jobType: String? = nil,
         status: JobStatus, dateCreated: String?, progress: JobProgress) {
        self.id = id
        self.jobNo = jobNo
        self.client = client
        self.project = project
        self.jobType = jobType
        self.status = status
        self.dateCreated = dateCreated
        self.progress = progress
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let jobNo = c.lenientString(.jobNo)
        id = c.lenientString(.id) ?? jobNo ?? UUID().uuidString
        self.jobNo = jobNo
        client = c.lenientString(.client)
        project = c.lenientString(.project)
        jobType = c.lenientString(.jobType)
        status = JobStatus(rawValue: c.lenientString(.status) ?? "")
        dateCreated = c.lenientString(.dateCreated)
        progress = c.lenient(JobProgress.self, .progress) ?? JobProgress()
        ledger = c.lenient(JobLedger.self, .ledger)
    }

    var createdDate: Date? { Formatters.parseDate(dateCreated) }
    /// Best display title.
    var displayTitle: String { project?.nonEmpty ?? jobNo ?? L("Untitled job") }
}

/// `progress` block on a job row.
struct JobProgress: Codable, Hashable, Sendable {
    var quotationCount: Int = 0
    var quotationStatus: QuotationStatus = .notCreated
    var invoiceCount: Int = 0
    var receiptCount: Int = 0
    var invoicedAmount: Double = 0
    var paidAmount: Double = 0
    var settled: Bool = false
    /// Sum of the job's quotation totals (0 = no quotation yet).
    var quotedAmount: Double = 0
    var currency: String?

    enum CodingKeys: String, CodingKey {
        case quotationCount = "quotation_count"
        case quotationStatus = "quotation_status"
        case invoiceCount = "invoice_count"
        case receiptCount = "receipt_count"
        case invoicedAmount = "invoiced_amount"
        case paidAmount = "paid_amount"
        case settled
        case quotedAmount = "quoted_amount"
        case currency
    }

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        quotationCount = c.lenientInt(.quotationCount) ?? 0
        quotationStatus = QuotationStatus(rawValue: c.lenientString(.quotationStatus) ?? "NOT_CREATED")
        invoiceCount = c.lenientInt(.invoiceCount) ?? 0
        receiptCount = c.lenientInt(.receiptCount) ?? 0
        invoicedAmount = c.lenientDouble(.invoicedAmount) ?? 0
        paidAmount = c.lenientDouble(.paidAmount) ?? 0
        settled = c.lenientBool(.settled) ?? false
        quotedAmount = c.lenientDouble(.quotedAmount) ?? 0
        currency = c.lenientString(.currency)
    }

    /// Stepper stage (Quoted → Invoiced → Paid → Received).
    var stage: JobStage {
        if settled { return .received }
        if paidAmount > 0 { return .paid }
        if invoiceCount > 0 { return .invoiced }
        if quotationCount > 0 || quotationStatus.exists { return .quoted }
        return .none
    }
}

/// The 4-step job pipeline shown by `ProgressStepper`.
enum JobStage: Int, CaseIterable, Comparable, Sendable {
    /// Nothing done yet (no quotation).
    case none = 0
    case quoted = 1
    case invoiced = 2
    case paid = 3
    case received = 4

    static func < (lhs: JobStage, rhs: JobStage) -> Bool { lhs.rawValue < rhs.rawValue }

    /// The four visible steps, in order.
    static let steps: [JobStage] = [.quoted, .invoiced, .paid, .received]

    var label: String {
        switch self {
        case .none: return L("Not Started")
        case .quoted: return L("Quoted")
        case .invoiced: return L("Invoiced")
        case .paid: return L("Paid")
        case .received: return L("Received")
        }
    }

    /// What the job is waiting on (jobs list pill).
    var waitingLabel: String {
        switch self {
        case .none: return L("Awaiting quote")
        case .quoted: return L("Awaiting invoice")
        case .invoiced: return L("Awaiting payment")
        case .paid: return L("Partly paid")
        case .received: return L("Settled")
        }
    }
}

// MARK: - Quotations list  (GET /agent/dashboard/quotations → {"quotations": [...]})

struct DashboardQuotationsResponse: Decodable, Sendable {
    var quotations: [DashboardQuotation]

    enum CodingKeys: String, CodingKey { case quotations }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        quotations = c.lenientArray(DashboardQuotation.self, .quotations)
    }
}

/// One summary row per quotation (`distinct_quotations`), newest first.
struct DashboardQuotation: Codable, Hashable, Sendable, Identifiable {
    var quoNo: String
    var status: QuotationStatus
    var dateIssued: String?
    var clientName: String?
    var projectName: String?
    var totalAmount: Double?
    var currency: String?
    /// Revision as stored (backend writes strings like "0").
    var revision: String?
    var itemCount: Int
    var dateCreated: String?
    /// omni-staged.yaml `quotation_fields.signed`: WE (the company representative) signed it.
    /// The client signing it back is the status ACCEPTED.
    var signed: Bool = false

    var id: String { quoNo }

    /// The one thing still to do, in order: we sign → send → the client signs it back.
    enum Step { case sign, send, clientSigned }

    var step: Step? {
        switch status {
        case .accepted, .rejected, .expired, .notCreated: return nil
        default: break
        }
        if !signed { return .sign }
        return status == .created ? .send : .clientSigned
    }

    enum CodingKeys: String, CodingKey {
        case quoNo = "quo_no"
        case status
        case dateIssued = "date_issued"
        case clientName = "client_name"
        case projectName = "project_name"
        case totalAmount = "total_amount"
        case currency, revision
        case itemCount = "item_count"
        case dateCreated = "date_created"
        case signed
    }

    init(quoNo: String, status: QuotationStatus, dateIssued: String? = nil, clientName: String? = nil, projectName: String? = nil, totalAmount: Double? = nil, currency: String? = nil, revision: String? = nil, itemCount: Int = 0, dateCreated: String? = nil) {
        self.quoNo = quoNo
        self.status = status
        self.dateIssued = dateIssued
        self.clientName = clientName
        self.projectName = projectName
        self.totalAmount = totalAmount
        self.currency = currency
        self.revision = revision
        self.itemCount = itemCount
        self.dateCreated = dateCreated
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        quoNo = c.lenientString(.quoNo) ?? ""
        status = QuotationStatus(rawValue: c.lenientString(.status) ?? "CREATED")
        dateIssued = c.lenientString(.dateIssued)
        clientName = c.lenientString(.clientName)
        projectName = c.lenientString(.projectName)
        totalAmount = c.lenientDouble(.totalAmount)
        currency = c.lenientString(.currency)
        revision = c.lenientString(.revision)
        itemCount = c.lenientInt(.itemCount) ?? 0
        dateCreated = c.lenientString(.dateCreated)
        signed = c.lenientBool(.signed) ?? (status == .accepted)
    }

    var issuedDate: Date? { Formatters.parseDate(dateIssued) }
    var createdDate: Date? { Formatters.parseDate(dateCreated) }
}

// MARK: - Home summary  (GET /agent/dashboard/summary?year=)

struct HomeSummary: Codable, Hashable, Sendable {
    var year: Int
    var jobs: JobsSummary
    var quotations: QuotationsSummary
    var invoices: InvoicesSummary
    var revenue: RevenueSummary
    /// What every trend is measured against (nil on older servers).
    var compare: SummaryComparison?

    enum CodingKeys: String, CodingKey { case year, jobs, quotations, invoices, revenue, compare }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        year = c.lenientInt(.year) ?? Calendar.current.component(.year, from: Date())
        jobs = c.lenient(JobsSummary.self, .jobs) ?? JobsSummary()
        quotations = c.lenient(QuotationsSummary.self, .quotations) ?? QuotationsSummary()
        invoices = c.lenient(InvoicesSummary.self, .invoices) ?? InvoicesSummary()
        revenue = c.lenient(RevenueSummary.self, .revenue) ?? RevenueSummary()
        compare = c.lenient(SummaryComparison.self, .compare)
    }
}

/// `{year, same_period, until}` — the period the Home trends compare against:
/// last year up to the same day (current year), or all of last year.
struct SummaryComparison: Codable, Hashable, Sendable {
    var year: Int
    var samePeriod: Bool
    /// Last day of the comparison period, "YYYY-MM-DD".
    var until: String?

    enum CodingKeys: String, CodingKey {
        case year
        case samePeriod = "same_period"
        case until
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        year = c.lenientInt(.year) ?? Calendar.current.component(.year, from: Date()) - 1
        samePeriod = c.lenientBool(.samePeriod) ?? false
        until = c.lenientString(.until)
    }
}

/// `{value, is_up, previous}` — percent change vs the comparison period
/// (`HomeSummary.compare`), and that period's value.
struct SummaryTrend: Codable, Hashable, Sendable {
    var value: Double = 0
    var isUp: Bool = true
    var previous: Double?

    enum CodingKeys: String, CodingKey {
        case value
        case isUp = "is_up"
        case previous
    }

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        value = c.lenientDouble(.value) ?? 0
        isUp = c.lenientBool(.isUp) ?? true
        previous = c.lenientDouble(.previous)
    }
}

struct JobsSummary: Codable, Hashable, Sendable {
    var active = 0, pending = 0, completed = 0, total = 0
    var trend = SummaryTrend()

    enum CodingKeys: String, CodingKey { case active, pending, completed, total, trend }

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        active = c.lenientInt(.active) ?? 0
        pending = c.lenientInt(.pending) ?? 0
        completed = c.lenientInt(.completed) ?? 0
        total = c.lenientInt(.total) ?? 0
        trend = c.lenient(SummaryTrend.self, .trend) ?? SummaryTrend()
    }
}

struct QuotationsSummary: Codable, Hashable, Sendable {
    /// CREATED
    var draft = 0
    /// ISSUED
    var sent = 0
    /// ACCEPTED (the client signed it back)
    var accepted = 0
    var total = 0
    /// Not signed by us yet / signed by us, not sent / sent, waiting for the client.
    var toSign = 0, toSend = 0, awaitingClient = 0
    var trend = SummaryTrend()

    enum CodingKeys: String, CodingKey {
        case draft, sent, accepted, total, trend
        case toSign = "to_sign", toSend = "to_send", awaitingClient = "awaiting_client"
    }

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        draft = c.lenientInt(.draft) ?? 0
        sent = c.lenientInt(.sent) ?? 0
        accepted = c.lenientInt(.accepted) ?? 0
        total = c.lenientInt(.total) ?? 0
        toSign = c.lenientInt(.toSign) ?? 0
        toSend = c.lenientInt(.toSend) ?? 0
        awaitingClient = c.lenientInt(.awaitingClient) ?? 0
        trend = c.lenient(SummaryTrend.self, .trend) ?? SummaryTrend()
    }
}

struct InvoicesSummary: Codable, Hashable, Sendable {
    var pending = 0, paid = 0, overdue = 0, total = 0
    var revenue: Double = 0
    /// NOTE: for invoices the backend's trend is the overdue %, not YoY.
    var trend = SummaryTrend()

    enum CodingKeys: String, CodingKey { case pending, paid, overdue, total, revenue, trend }

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        pending = c.lenientInt(.pending) ?? 0
        paid = c.lenientInt(.paid) ?? 0
        overdue = c.lenientInt(.overdue) ?? 0
        total = c.lenientInt(.total) ?? 0
        revenue = c.lenientDouble(.revenue) ?? 0
        trend = c.lenient(SummaryTrend.self, .trend) ?? SummaryTrend()
    }
}

struct RevenueSummary: Codable, Hashable, Sendable {
    /// Total invoiced amount for the year.
    var total: Double = 0
    var currency = "MOP"
    var trend = SummaryTrend()

    enum CodingKeys: String, CodingKey { case total, currency, trend }

    init() {}

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        total = c.lenientDouble(.total) ?? 0
        currency = c.lenientString(.currency) ?? "MOP"
        trend = c.lenient(SummaryTrend.self, .trend) ?? SummaryTrend()
    }
}

// MARK: - Job detail  (GET /agent/dashboard/jobs/{id} → {"job": {...}})

struct JobDetailResponse: Decodable, Sendable {
    var job: JobDetail
}

struct JobDetail: Codable, Hashable, Sendable, Identifiable {
    var id: String
    var jobNo: String?
    var title: String?
    var status: JobStatus
    var startDate: String?
    var notes: String?
    /// Raw `quotation_status` on the job record (often null — prefer `latestQuotationStatus`).
    var quoteStatus: String?
    var invoiceStatus: String?
    var receiptStatus: String?
    var createdAt: String?
    var updatedAt: String?
    var company: JobCompany?
    var quotations: [JobQuotation]
    var invoices: [JobInvoice]
    /// Payments received (one receipt each), newest first.
    var receipts: [JobReceipt] = []
    /// What happened to the job's quotations / invoices / receipts, newest first.
    var history: [JobHistoryEvent] = []
    /// The job's money columns (應收 / 應付 / 理論毛利潤 / 已收 / 已付 / 已實現毛利潤 …).
    var ledger: JobLedger?
    /// Vendor bills for subcontracted work, oldest first.
    var payables: [JobPayable] = []

    enum CodingKeys: String, CodingKey {
        case id
        case jobNo = "job_no"
        case title, status
        case startDate = "start_date"
        case notes
        case quoteStatus = "quote_status"
        case invoiceStatus = "invoice_status"
        case receiptStatus = "receipt_status"
        case createdAt = "created_at"
        case updatedAt = "updated_at"
        case company, quotations, invoices, receipts, history, ledger, payables
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let jobNo = c.lenientString(.jobNo)
        id = c.lenientString(.id) ?? jobNo ?? ""
        self.jobNo = jobNo
        title = c.lenientString(.title)
        status = JobStatus(rawValue: c.lenientString(.status) ?? "")
        startDate = c.lenientString(.startDate)
        notes = c.lenientString(.notes)
        quoteStatus = c.lenientString(.quoteStatus)
        invoiceStatus = c.lenientString(.invoiceStatus)
        receiptStatus = c.lenientString(.receiptStatus)
        createdAt = c.lenientString(.createdAt)
        updatedAt = c.lenientString(.updatedAt)
        company = c.lenient(JobCompany.self, .company)
        quotations = c.lenientArray(JobQuotation.self, .quotations)
        invoices = c.lenientArray(JobInvoice.self, .invoices)
        receipts = c.lenientArray(JobReceipt.self, .receipts)
        history = c.lenientArray(JobHistoryEvent.self, .history)
        ledger = c.lenient(JobLedger.self, .ledger)
        payables = c.lenientArray(JobPayable.self, .payables)
    }

    var createdDate: Date? { Formatters.parseDate(createdAt) }
    var displayTitle: String { title?.nonEmpty ?? jobNo ?? L("Untitled job") }

    /// Status of the most relevant quotation (latest issued date), else NOT_CREATED.
    var latestQuotationStatus: QuotationStatus {
        quotations.max { ($0.dateIssued ?? "") < ($1.dateIssued ?? "") }?.status ?? .notCreated
    }

    /// Stepper stage derived from quotations/invoices (no payments exist yet).
    var stage: JobStage {
        let paid = invoices.contains { !$0.payments.isEmpty }
        if paid { return .paid }
        if !invoices.isEmpty { return .invoiced }
        if !quotations.isEmpty { return .quoted }
        return .none
    }

    /// Chat context for "Ask Omni about this job".
    var financeContext: FinanceContext {
        FinanceContext(activeJobNo: jobNo, activeQuoNo: quotations.first?.quoNo)
    }
}

/// Overview "Company" card (built from job + first quotation).
struct JobCompany: Codable, Hashable, Sendable {
    var name: String?
    var phone: String?
    var address: String?
    var contactName: String?
    var email: String?

    enum CodingKeys: String, CodingKey {
        case name, phone, address
        case contactName = "contact_name"
        case email
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        name = c.lenientString(.name)
        phone = c.lenientString(.phone)
        address = c.lenientString(.address)
        contactName = c.lenientString(.contactName)
        email = c.lenientString(.email)
    }
}

/// Quotation row on the job detail page.
struct JobQuotation: Codable, Hashable, Sendable, Identifiable {
    var id: String
    var quoNo: String
    var dateIssued: String?
    var status: QuotationStatus
    var currency: String?
    var totalAmount: Double?
    var revisionNo: Int
    var itemCount: Int
    var items: [QuotationLineItem]
    /// omni-staged.yaml `quotation_fields.signed` (see `DashboardQuotation.signed`).
    var signed: Bool = false

    enum CodingKeys: String, CodingKey {
        case id
        case quoNo = "quo_no"
        case dateIssued = "date_issued"
        case status, currency
        case totalAmount = "total_amount"
        case revisionNo = "revision_no"
        case itemCount = "item_count"
        case items, signed
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let quoNo = c.lenientString(.quoNo) ?? c.lenientString(.id) ?? ""
        self.quoNo = quoNo
        id = c.lenientString(.id) ?? quoNo
        dateIssued = c.lenientString(.dateIssued)
        status = QuotationStatus(rawValue: c.lenientString(.status) ?? "CREATED")
        currency = c.lenientString(.currency)
        totalAmount = c.lenientDouble(.totalAmount)
        revisionNo = c.lenientInt(.revisionNo) ?? 0
        items = c.lenientArray(QuotationLineItem.self, .items)
        itemCount = c.lenientInt(.itemCount) ?? items.count
        signed = c.lenientBool(.signed) ?? (status == .accepted)
    }

    var issuedDate: Date? { Formatters.parseDate(dateIssued) }
}

/// Quotation line item (job detail `items` and render `quotation_data.project_items`).
struct QuotationLineItem: Codable, Hashable, Sendable, Identifiable {
    var no: Int?
    var content: String?
    var quantity: Double?
    var unit: String?
    var unitPrice: Double?
    var discount: Double?
    var subtotal: Double?

    /// Stable-enough identity for ForEach (line number + text).
    var id: String { "\(no ?? 0)|\(content ?? "")|\(subtotal ?? 0)" }

    enum CodingKeys: String, CodingKey {
        case no, content, quantity, unit
        case unitPrice = "unit_price"
        case discount, subtotal
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        no = c.lenientInt(.no)
        content = c.lenientString(.content)
        quantity = c.lenientDouble(.quantity)
        unit = c.lenientString(.unit)
        unitPrice = c.lenientDouble(.unitPrice)
        discount = c.lenientDouble(.discount)
        subtotal = c.lenientDouble(.subtotal)
    }
}

/// Invoice card on the job detail page (`_invoices_for_project`).
struct JobInvoice: Codable, Hashable, Sendable, Identifiable {
    var id: String
    var invoiceNo: String
    var status: InvoiceStatus
    var dateIssued: String?
    var dateDue: String?
    var totalAmount: Double?
    var currency: String?
    var items: [InvoiceLineItem]
    /// Always empty today (no payments domain yet).
    var payments: [JSONValue]

    enum CodingKeys: String, CodingKey {
        case id
        case invoiceNo = "invoice_no"
        case status
        case dateIssued = "date_issued"
        case dateDue = "date_due"
        case totalAmount = "total_amount"
        case currency, items, payments
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        let invoiceNo = c.lenientString(.invoiceNo) ?? c.lenientString(.id) ?? ""
        self.invoiceNo = invoiceNo
        id = c.lenientString(.id) ?? invoiceNo
        status = InvoiceStatus(rawValue: c.lenientString(.status) ?? "ISSUED")
        dateIssued = c.lenientString(.dateIssued)
        dateDue = c.lenientString(.dateDue)
        totalAmount = c.lenientDouble(.totalAmount)
        currency = c.lenientString(.currency)
        items = c.lenientArray(InvoiceLineItem.self, .items)
        payments = c.lenientArray(JSONValue.self, .payments)
    }

    var issuedDate: Date? { Formatters.parseDate(dateIssued) }
}

struct InvoiceLineItem: Codable, Hashable, Sendable, Identifiable {
    var description: String?
    var quantity: Double?
    var unit: String?
    var unitPrice: Double?
    var amount: Double?

    var id: String { "\(description ?? "")|\(amount ?? 0)|\(quantity ?? 0)" }

    enum CodingKeys: String, CodingKey {
        case description, quantity, unit
        case unitPrice = "unit_price"
        case amount
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        description = c.lenientString(.description)
        quantity = c.lenientDouble(.quantity)
        unit = c.lenientString(.unit)
        unitPrice = c.lenientDouble(.unitPrice)
        amount = c.lenientDouble(.amount)
    }
}

// MARK: - Mutations

/// `DELETE /agent/dashboard/jobs/{id}` → `{"deleted": true, "id": ...}`.
/// `DELETE /agent/dashboard/quotations/{quo_no}` → `{ deleted, quo_no }`.
struct DeleteQuotationResponse: Decodable, Sendable {
    var deleted: Bool
    var quoNo: String?

    enum CodingKeys: String, CodingKey { case deleted, quoNo = "quo_no" }
}

struct DeleteJobResponse: Decodable, Sendable {
    var deleted: Bool
    var id: String?

    enum CodingKeys: String, CodingKey { case deleted, id }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        deleted = c.lenientBool(.deleted) ?? false
        id = c.lenientString(.id)
    }
}

/// `PATCH /agent/dashboard/quotations/{quo_no}/status` body.
struct QuotationStatusUpdateRequest: Encodable, Sendable {
    var status: String
}

/// `PATCH .../status` response. Invalid transitions return HTTP 400 `{detail}` → `APIError.http`.
struct QuotationStatusUpdateResponse: Decodable, Sendable {
    var success: Bool
    var quoNo: String?
    var status: QuotationStatus
    var itemsUpdated: Int

    enum CodingKeys: String, CodingKey {
        case success
        case quoNo = "quo_no"
        case status
        case itemsUpdated = "items_updated"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        success = c.lenientBool(.success) ?? true
        quoNo = c.lenientString(.quoNo)
        status = QuotationStatus(rawValue: c.lenientString(.status) ?? "")
        itemsUpdated = c.lenientInt(.itemsUpdated) ?? 0
    }
}

// MARK: - Render  (GET /agent/dashboard/quotations/{quo_no}/render → {"document": {...}})

/// `PUT .../quotations/{quo_no}` body. nil fields are left out (unchanged);
/// `items` replaces every line item; `fields` sets non-item template props.
struct QuotationEditRequest: Encodable, Sendable {
    struct Item: Encodable, Sendable {
        var description: String
        var quantity: Double
        var unit: String
        var unitPrice: Double

        enum CodingKeys: String, CodingKey {
            case description, quantity, unit
            case unitPrice = "unit_price"
        }
    }

    var clientName: String?
    var clientAddress: String?
    var clientPhone: String?
    var projectName: String?
    var date: String?
    var items: [Item]?
    var fields: [String: String]?

    var isEmpty: Bool {
        clientName == nil && clientAddress == nil && clientPhone == nil && projectName == nil
            && date == nil && items == nil && (fields ?? [:]).isEmpty
    }

    enum CodingKeys: String, CodingKey {
        case clientName = "client_name"
        case clientAddress = "client_address"
        case clientPhone = "client_phone"
        case projectName = "project_name"
        case date, items, fields
    }
}

/// `PUT .../quotations/{quo_no}/signature` body. `image` = PNG data URL; nil clears it.
struct QuotationSignRequest: Encodable, Sendable {
    var fieldKey: String
    var image: String?

    enum CodingKeys: String, CodingKey {
        case fieldKey = "field_key"
        case image
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(fieldKey, forKey: .fieldKey)
        try c.encode(image, forKey: .image)   // explicit null = clear
    }
}

struct QuotationRenderResponse: Decodable, Sendable {
    var document: RenderedQuotation
}

/// `GET /agent/dashboard/invoices` — every invoice with its status and what is still owed.
struct DashboardInvoicesResponse: Decodable, Sendable {
    var invoices: [DashboardInvoice]
}

struct DashboardInvoice: Codable, Hashable, Sendable, Identifiable {
    var id: String
    var invoiceNo: String
    var status: InvoiceStatus
    var dateIssued: String?
    var dateCreated: String?
    var clientName: String?
    var projectName: String?
    var quoRef: String?
    var jobNo: String?
    var itemCount: Int?
    var totalAmount: Double?
    var currency: String?
    var paidAmount: Double?
    var balance: Double?

    enum CodingKeys: String, CodingKey {
        case id, status, currency, balance
        case invoiceNo = "invoice_no"
        case dateIssued = "date_issued"
        case dateCreated = "date_created"
        case clientName = "client_name"
        case projectName = "project_name"
        case quoRef = "quo_ref"
        case jobNo = "job_no"
        case itemCount = "item_count"
        case totalAmount = "total_amount"
        case paidAmount = "paid_amount"
    }

    /// Made but not sent to the client yet.
    var isToSend: Bool { status == .draft }
    /// Sent, with money still owed.
    var isAwaitingPayment: Bool {
        [.issued, .partiallyPaid, .overdue].contains(status) && (balance ?? totalAmount ?? 0) > 0.005
    }
}

extension [DashboardInvoice] {
    /// Approvals badge share: invoices to send + invoices awaiting payment.
    var approvalsPendingCount: Int { filter { $0.isToSend || $0.isAwaitingPayment }.count }
}

struct InvoiceStatusUpdateRequest: Encodable, Sendable {
    var status: String
}

struct InvoiceStatusUpdateResponse: Decodable, Sendable {
    var status: String?
}

/// `GET …/invoices/{inv_no}/render` — the invoice as a chat-style attachment.
struct InvoiceRenderResponse: Decodable, Sendable {
    var document: AttachedDocument
}

/// Output of `fill_and_render_quotation_tool`. `jsxCode`/`data` are nil when
/// no template matched — fall back to the native summary from `quotationData`.
struct RenderedQuotation: Codable, Hashable, Sendable {
    var success: Bool
    var quotationNo: String
    var templateName: String?
    var docType: String
    var quotationData: QuotationUIData?
    /// Template props (schema defaults + values), keys preserved.
    var data: JSONValue?
    var jsxCode: String?
    /// CREATED / ISSUED / ACCEPTED (the client signed it back). Saved quotations only.
    var quotationStatus: String?

    enum CodingKeys: String, CodingKey {
        case success
        case quotationStatus = "quotation_status"
        case quotationNo = "quotation_no"
        case templateName = "template_name"
        case docType = "doc_type"
        case quotationData = "quotation_data"
        case data
        case jsxCode = "jsx_code"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        success = c.lenientBool(.success) ?? true
        quotationNo = c.lenientString(.quotationNo) ?? ""
        templateName = c.lenientString(.templateName)
        docType = c.lenientString(.docType) ?? "quotation"
        quotationData = c.lenient(QuotationUIData.self, .quotationData)
        data = c.json(.data)
        jsxCode = c.lenientString(.jsxCode)
        quotationStatus = c.lenientString(.quotationStatus)
    }

    /// As an `AttachedDocument` (same shape chat uses). Always returns a value;
    /// check `hasRenderableJSX` before using the web renderer.
    var asAttachedDocument: AttachedDocument {
        AttachedDocument(
            id: quotationNo,
            name: "\(quotationNo) Quotation",
            docType: docType,
            jsxCode: jsxCode,
            data: data
        )
    }
}

/// Flat quotation payload (`_build_ui_data`) — for the native summary view.
struct QuotationUIData: Codable, Hashable, Sendable {
    var quotationNo: String?
    var revision: String?
    var date: String?
    var projectName: String?
    var clientName: String?
    var clientAddress: String?
    var clientPhone: String?
    var projectItems: [QuotationLineItem]
    var totalAmount: Double?
    var currency: String?

    enum CodingKeys: String, CodingKey {
        case quotationNo = "quotation_no"
        case revision, date
        case projectName = "project_name"
        case clientName = "client_name"
        case clientAddress = "client_address"
        case clientPhone = "client_phone"
        case projectItems = "project_items"
        case totalAmount = "total_amount"
        case currency
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        quotationNo = c.lenientString(.quotationNo)
        revision = c.lenientString(.revision)
        date = c.lenientString(.date)
        projectName = c.lenientString(.projectName)
        clientName = c.lenientString(.clientName)
        clientAddress = c.lenientString(.clientAddress)
        clientPhone = c.lenientString(.clientPhone)
        projectItems = c.lenientArray(QuotationLineItem.self, .projectItems)
        totalAmount = c.lenientDouble(.totalAmount)
        currency = c.lenientString(.currency)
    }
}

// MARK: - Helpers

extension String {
    /// `nil` when empty/whitespace.
    var nonEmpty: String? {
        let trimmed = trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? nil : self
    }
}


/// One change to a job's quotation / invoice (`history` on the job detail;
/// backend `_history_for_job`). Same-kind changes in one request arrive merged.
struct JobHistoryEvent: Codable, Hashable, Sendable, Identifiable {
    var id: String
    var at: String?
    /// "quotation" | "invoice" | "receipt" | "payable"
    var docType: String
    var docNo: String
    /// created | items_added | item_changed | client_changed | status | edited | signed | unsigned | deleted
    var kind: String
    var detail: String?
    var count: Int
    var total: Double?
    var currency: String?

    enum CodingKeys: String, CodingKey {
        case id, at, kind, detail, count, total, currency
        case docType = "doc_type"
        case docNo = "doc_no"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        docType = c.lenientString(.docType) ?? "quotation"
        docNo = c.lenientString(.docNo) ?? ""
        kind = c.lenientString(.kind) ?? ""
        at = c.lenientString(.at)
        id = c.lenientString(.id) ?? "\(docNo)-\(kind)-\(at ?? "")"
        detail = c.lenientString(.detail)
        count = c.lenientInt(.count) ?? 1
        total = c.lenientDouble(.total)
        currency = c.lenientString(.currency)
    }

    var date: Date? { Formatters.parseDate(at) }
    var isQuotation: Bool { docType == "quotation" }
    var isInvoice: Bool { docType == "invoice" }
    var isReceipt: Bool { docType == "receipt" }
    /// A vendor bill (kind "created") or a payment to a vendor (kind "paid").
    var isPayable: Bool { docType == "payable" }
}

/// A payment received (`receipts` on job detail / `GET /agent/dashboard/receipts`).
struct JobReceipt: Codable, Hashable, Sendable, Identifiable {
    var id: String
    var receiptNo: String
    var status: InvoiceStatus
    var date: String?
    var dateCreated: String?
    var receivedFrom: String?
    var projectName: String?
    var invRef: String?
    var jobNo: String?
    var amount: Double?
    var currency: String?
    var bankName: String?
    var checkNumber: String?

    enum CodingKeys: String, CodingKey {
        case id, status, date, amount, currency
        case receiptNo = "receipt_no"
        case dateCreated = "date_created"
        case receivedFrom = "received_from"
        case projectName = "project_name"
        case invRef = "inv_ref"
        case jobNo = "job_no"
        case bankName = "bank_name"
        case checkNumber = "check_number"
    }

    /// Made but not given / sent to the client yet.
    var isToSend: Bool { status == .draft }

    /// How it was paid, from the receipt's 支票/轉賬 line: "Cheque 888999", "Bank transfer",
    /// "Cash". A blank line means cash — that line is only filled for cheques and transfers.
    var paymentMethodLabel: String {
        let line = (checkNumber ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let lower = line.lowercased()
        if line.isEmpty || ["現金", "现金", "cash"].contains(lower) { return L("Cash") }
        if lower.hasPrefix("跨行") || lower.hasPrefix("interbank") { return L("Interbank transfer") }
        for word in ["轉賬", "转账", "transfer", "bank transfer"] where lower.hasPrefix(word) {
            let ref = String(line.dropFirst(word.count)).trimmingCharacters(in: .whitespacesAndNewlines)
            return ref.isEmpty ? L("Bank transfer") : L("Bank transfer %@", ref)
        }
        for word in ["支票", "cheque", "check"] where lower.hasPrefix(word) {
            let no = String(line.dropFirst(word.count)).trimmingCharacters(in: .whitespacesAndNewlines)
            return no.isEmpty ? L("Cheque") : L("Cheque %@", no)
        }
        return L("Cheque %@", line)   // a bare cheque number
    }
}

/// `GET /agent/dashboard/receipts`.
struct DashboardReceiptsResponse: Decodable, Sendable {
    var receipts: [JobReceipt]
}

extension [JobReceipt] {
    /// Approvals badge share: receipts to send.
    var approvalsPendingCount: Int { filter(\.isToSend).count }
}



// MARK: - Job ledger & vendor bills

/// A job's money, client side and vendor side (backend `ledger_service`).
struct JobLedger: Codable, Hashable, Sendable {
    var quoted = 0.0
    var receivable = 0.0        // 應收 — invoiced
    var payable = 0.0           // 應付 — vendor bills
    var grossProfit = 0.0       // 理論毛利潤 = 應收 − 應付
    var received = 0.0          // 已收
    var paidOut = 0.0           // 已付
    var realizedProfit = 0.0    // 已實現毛利潤 = 已收 − 已付
    var unreceived = 0.0        // 未收
    var unpaid = 0.0            // 未付

    enum CodingKeys: String, CodingKey {
        case quoted, receivable, payable, received, unreceived, unpaid
        case grossProfit = "gross_profit"
        case paidOut = "paid_out"
        case realizedProfit = "realized_profit"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        func d(_ k: CodingKeys) -> Double { (try? c.decodeIfPresent(Double.self, forKey: k)) ?? 0 }
        quoted = d(.quoted); receivable = d(.receivable); payable = d(.payable); grossProfit = d(.grossProfit)
        received = d(.received); paidOut = d(.paidOut); realizedProfit = d(.realizedProfit)
        unreceived = d(.unreceived); unpaid = d(.unpaid)
    }
}

/// One vendor bill (應付) and the payments made on it (已付).
struct JobPayable: Codable, Hashable, Sendable, Identifiable {
    var payNo: String
    var vendorName: String?
    var description: String?
    var amount: Double
    var paid: Double
    var balance: Double
    var status: String          // OPEN / PARTIALLY_PAID / PAID
    var date: String?
    /// When it must be paid (its own deadline, else payment_terms.default_days after `date`).
    var dueDate: String?
    /// Payments made on this bill (date / method / cheque no.), oldest first.
    var payments: [VendorPayment] = []
    var id: String { payNo }

    enum CodingKeys: String, CodingKey {
        case payNo = "pay_no"
        case vendorName = "vendor_name"
        case dueDate = "due_date"
        case description, amount, paid, balance, status, date, payments
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        payNo = c.lenientString(.payNo) ?? UUID().uuidString
        vendorName = c.lenientString(.vendorName)
        dueDate = c.lenientString(.dueDate)
        description = c.lenientString(.description)
        amount = (try? c.decodeIfPresent(Double.self, forKey: .amount)) ?? 0
        paid = (try? c.decodeIfPresent(Double.self, forKey: .paid)) ?? 0
        balance = (try? c.decodeIfPresent(Double.self, forKey: .balance)) ?? 0
        status = c.lenientString(.status) ?? "OPEN"
        date = c.lenientString(.date)
        payments = (try? c.decodeIfPresent([VendorPayment].self, forKey: .payments)) ?? []
    }

    var isPaid: Bool { status == "PAID" }
}

/// One payment made on a vendor bill.
struct VendorPayment: Codable, Hashable, Sendable {
    var date: String?
    var amount: Double
    var method: String?
    var checkNumber: String?
    var bankName: String?

    enum CodingKeys: String, CodingKey {
        case date, amount, method
        case checkNumber = "check_number"
        case bankName = "bank_name"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        date = c.lenientString(.date)
        amount = (try? c.decodeIfPresent(Double.self, forKey: .amount)) ?? 0
        method = c.lenientString(.method)
        checkNumber = c.lenientString(.checkNumber)
        bankName = c.lenientString(.bankName)
    }
}
