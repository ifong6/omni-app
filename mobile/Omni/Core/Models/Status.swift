import SwiftUI

/// Status enums for backend string statuses. Each has an `unknown(String)`
/// fallback so a new backend value never breaks decoding, plus a display
/// `label` and a `tone` (mapped to a color by `StatusTone.color`).

/// Semantic color for status badges.
enum StatusTone: String, Sendable, Hashable {
    case neutral, info, success, warning, danger, accent

    var color: Color {
        switch self {
        case .neutral: return Theme.Status.gray
        case .info: return Theme.Status.blue
        case .success: return Theme.Status.green
        case .warning: return Theme.Status.amber
        case .danger: return Theme.Status.red
        case .accent: return Theme.Colors.primary
        }
    }
}

/// Common shape for string-backed status enums.
protocol StringStatus: Codable, Hashable, Sendable, CustomStringConvertible {
    init(rawValue: String)
    var rawValue: String { get }
    var label: String { get }
    var tone: StatusTone { get }
}

extension StringStatus {
    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        let raw = (try? container.decode(String.self)) ?? ""
        self.init(rawValue: raw)
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        try container.encode(rawValue)
    }

    var description: String { rawValue }
    var color: Color { tone.color }

    /// "IN_PROGRESS" → "In Progress".
    static func humanize(_ raw: String) -> String {
        guard !raw.isEmpty else { return "Unknown" }
        return raw.replacingOccurrences(of: "_", with: " ").lowercased().capitalized
    }
}

// MARK: - Quotation

/// backend/finance_agent/utils/constants.py `QuotationStatus`.
/// Lifecycle: CREATED → ISSUED (sent) → ACCEPTED (signed). NOT_CREATED = job has no quotation.
enum QuotationStatus: StringStatus {
    case notCreated, created, issued, accepted, rejected, expired
    case unknown(String)

    init(rawValue: String) {
        switch rawValue.uppercased() {
        case "NOT_CREATED": self = .notCreated
        case "CREATED": self = .created
        case "ISSUED": self = .issued
        case "ACCEPTED": self = .accepted
        case "REJECTED": self = .rejected
        case "EXPIRED": self = .expired
        default: self = .unknown(rawValue)
        }
    }

    var rawValue: String {
        switch self {
        case .notCreated: return "NOT_CREATED"
        case .created: return "CREATED"
        case .issued: return "ISSUED"
        case .accepted: return "ACCEPTED"
        case .rejected: return "REJECTED"
        case .expired: return "EXPIRED"
        case .unknown(let raw): return raw
        }
    }

    var label: String {
        switch self {
        case .notCreated: return L("Not Created")
        case .created: return L("Draft")
        case .issued: return L("Sent")
        case .accepted: return L("Client signed")
        case .rejected: return L("Rejected")
        case .expired: return L("Expired")
        case .unknown(let raw): return Self.humanize(raw)
        }
    }

    var tone: StatusTone {
        switch self {
        case .notCreated: return .neutral
        case .created: return .info
        case .issued: return .warning
        case .accepted: return .success
        case .rejected: return .danger
        case .expired: return .neutral
        case .unknown: return .neutral
        }
    }

    /// Next status for the job page's button (CREATED → ISSUED, ISSUED → ACCEPTED).
    var nextStatus: QuotationStatus? {
        switch self {
        case .created: return .issued
        case .issued: return .accepted
        default: return nil
        }
    }

    /// True once a quotation exists (anything but NOT_CREATED).
    var exists: Bool { self != .notCreated }
}

// MARK: - Job

/// backend/finance_agent/utils/constants.py `JobStatus`.
enum JobStatus: StringStatus {
    case new, inProgress, completed, cancelled
    case unknown(String)

    init(rawValue: String) {
        switch rawValue.uppercased() {
        case "NEW": self = .new
        case "IN_PROGRESS": self = .inProgress
        case "COMPLETED": self = .completed
        case "CANCELLED", "CANCELED": self = .cancelled
        default: self = .unknown(rawValue)
        }
    }

    var rawValue: String {
        switch self {
        case .new: return "NEW"
        case .inProgress: return "IN_PROGRESS"
        case .completed: return "COMPLETED"
        case .cancelled: return "CANCELLED"
        case .unknown(let raw): return raw
        }
    }

    var label: String {
        switch self {
        case .new: return L("New")
        case .inProgress: return L("In Progress")
        case .completed: return L("Completed")
        case .cancelled: return L("Cancelled")
        case .unknown(let raw): return Self.humanize(raw)
        }
    }

    var tone: StatusTone {
        switch self {
        case .new: return .info
        case .inProgress: return .warning
        case .completed: return .success
        case .cancelled: return .danger
        case .unknown: return .neutral
        }
    }
}

// MARK: - Invoice

/// Invoice card status. Backend currently always returns "ISSUED".
enum InvoiceStatus: StringStatus {
    case draft, issued, partiallyPaid, paid, overdue, cancelled
    case unknown(String)

    init(rawValue: String) {
        switch rawValue.uppercased() {
        case "DRAFT", "CREATED": self = .draft
        case "ISSUED", "SENT": self = .issued
        case "PARTIALLY_PAID", "PARTIAL": self = .partiallyPaid
        case "PAID", "SETTLED": self = .paid
        case "OVERDUE": self = .overdue
        case "CANCELLED", "CANCELED", "VOID": self = .cancelled
        default: self = .unknown(rawValue)
        }
    }

    var rawValue: String {
        switch self {
        case .draft: return "DRAFT"
        case .issued: return "ISSUED"
        case .partiallyPaid: return "PARTIALLY_PAID"
        case .paid: return "PAID"
        case .overdue: return "OVERDUE"
        case .cancelled: return "CANCELLED"
        case .unknown(let raw): return raw
        }
    }

    var label: String {
        switch self {
        case .draft: return L("Draft")
        case .issued: return L("Issued")
        case .partiallyPaid: return L("Partially Paid")
        case .paid: return L("Paid")
        case .overdue: return L("Overdue")
        case .cancelled: return L("Cancelled")
        case .unknown(let raw): return Self.humanize(raw)
        }
    }

    var tone: StatusTone {
        switch self {
        case .draft: return .neutral
        case .issued: return .info
        case .partiallyPaid: return .warning
        case .paid: return .success
        case .overdue: return .danger
        case .cancelled: return .neutral
        case .unknown: return .neutral
        }
    }
}

// MARK: - Reconciliation

/// backend/feature/reconcile_engine/models/action.py `ExceptionStatus`.
enum ExceptionStatus: StringStatus {
    case open, approved, rejected, pendingDocs, inTransit, escalated
    case unknown(String)

    init(rawValue: String) {
        switch rawValue.uppercased() {
        case "OPEN": self = .open
        case "APPROVED": self = .approved
        case "REJECTED": self = .rejected
        case "PENDING_DOCS": self = .pendingDocs
        case "IN_TRANSIT": self = .inTransit
        case "ESCALATED": self = .escalated
        default: self = .unknown(rawValue)
        }
    }

    var rawValue: String {
        switch self {
        case .open: return "OPEN"
        case .approved: return "APPROVED"
        case .rejected: return "REJECTED"
        case .pendingDocs: return "PENDING_DOCS"
        case .inTransit: return "IN_TRANSIT"
        case .escalated: return "ESCALATED"
        case .unknown(let raw): return raw
        }
    }

    var label: String {
        switch self {
        case .open: return L("Open")
        case .approved: return L("Approved")
        case .rejected: return L("Rejected")
        case .pendingDocs: return L("Pending Docs")
        case .inTransit: return L("In Transit")
        case .escalated: return L("Escalated")
        case .unknown(let raw): return Self.humanize(raw)
        }
    }

    var tone: StatusTone {
        switch self {
        case .open: return .warning
        case .approved: return .success
        case .rejected: return .danger
        case .pendingDocs: return .info
        case .inTransit: return .info
        case .escalated: return .accent
        case .unknown: return .neutral
        }
    }

    /// Terminal states accept no further actions (backend VALID_TRANSITIONS).
    var isResolved: Bool { self == .approved || self == .rejected }

    /// Actions the backend allows from this status.
    var allowedActions: [ExceptionAction] {
        switch self {
        case .open: return [.approve, .reject, .requestDocs, .escalate]
        case .pendingDocs, .inTransit: return [.approve, .reject, .escalate]
        case .escalated: return [.approve, .reject]
        default: return []
        }
    }
}

/// `ActionRequest.action` values (exception_service `_ACTION_TO_STATUS`).
enum ExceptionAction: String, Codable, CaseIterable, Sendable, Identifiable {
    case approve = "APPROVE"
    case reject = "REJECT"
    case requestDocs = "REQUEST_DOCS"
    case escalate = "ESCALATE"

    var id: String { rawValue }

    var label: String {
        switch self {
        case .approve: return L("Approve")
        case .reject: return L("Reject")
        case .requestDocs: return L("Request Docs")
        case .escalate: return L("Escalate")
        }
    }

    var systemImage: String {
        switch self {
        case .approve: return "checkmark.circle.fill"
        case .reject: return "xmark.circle.fill"
        case .requestDocs: return "doc.badge.plus"
        case .escalate: return "arrow.up.circle.fill"
        }
    }

    var tone: StatusTone {
        switch self {
        case .approve: return .success
        case .reject: return .danger
        case .requestDocs: return .info
        case .escalate: return .accent
        }
    }
}

/// exception_report.py `IssueType`.
enum IssueType: StringStatus {
    case feeOrRounding, delayedEntry, missingInExcel, missingInBank, duplicateRecord, descriptionMismatch
    case unknown(String)

    init(rawValue: String) {
        switch rawValue.uppercased() {
        case "FEE_OR_ROUNDING": self = .feeOrRounding
        case "DELAYED_ENTRY": self = .delayedEntry
        case "MISSING_IN_EXCEL": self = .missingInExcel
        case "MISSING_IN_BANK": self = .missingInBank
        case "DUPLICATE_RECORD": self = .duplicateRecord
        case "DESCRIPTION_MISMATCH": self = .descriptionMismatch
        default: self = .unknown(rawValue)
        }
    }

    var rawValue: String {
        switch self {
        case .feeOrRounding: return "FEE_OR_ROUNDING"
        case .delayedEntry: return "DELAYED_ENTRY"
        case .missingInExcel: return "MISSING_IN_EXCEL"
        case .missingInBank: return "MISSING_IN_BANK"
        case .duplicateRecord: return "DUPLICATE_RECORD"
        case .descriptionMismatch: return "DESCRIPTION_MISMATCH"
        case .unknown(let raw): return raw
        }
    }

    var label: String {
        switch self {
        case .feeOrRounding: return L("Fee / Rounding")
        case .delayedEntry: return L("Delayed Entry")
        case .missingInExcel: return L("Missing in Ledger")
        case .missingInBank: return L("Missing in Bank")
        case .duplicateRecord: return L("Duplicate")
        case .descriptionMismatch: return L("Description Mismatch")
        case .unknown(let raw): return Self.humanize(raw)
        }
    }

    var tone: StatusTone {
        switch self {
        case .feeOrRounding, .descriptionMismatch: return .info
        case .delayedEntry: return .warning
        case .missingInExcel, .missingInBank, .duplicateRecord: return .danger
        case .unknown: return .neutral
        }
    }

    var systemImage: String {
        switch self {
        case .feeOrRounding: return "plusminus.circle"
        case .delayedEntry: return "clock.badge.exclamationmark"
        case .missingInExcel: return "tablecells.badge.ellipsis"
        case .missingInBank: return "building.columns"
        case .duplicateRecord: return "doc.on.doc"
        case .descriptionMismatch: return "text.badge.xmark"
        case .unknown: return "questionmark.circle"
        }
    }
}

/// diff_row.py `FieldStatus`.
enum FieldMatchStatus: StringStatus {
    case match, partial, mismatch, missing
    case unknown(String)

    init(rawValue: String) {
        switch rawValue.uppercased() {
        case "MATCH": self = .match
        case "PARTIAL": self = .partial
        case "MISMATCH": self = .mismatch
        case "MISSING": self = .missing
        default: self = .unknown(rawValue)
        }
    }

    var rawValue: String {
        switch self {
        case .match: return "MATCH"
        case .partial: return "PARTIAL"
        case .mismatch: return "MISMATCH"
        case .missing: return "MISSING"
        case .unknown(let raw): return raw
        }
    }

    var label: String { Self.humanize(rawValue) }

    var tone: StatusTone {
        switch self {
        case .match: return .success
        case .partial: return .warning
        case .mismatch: return .danger
        case .missing: return .neutral
        case .unknown: return .neutral
        }
    }
}

/// reconciliation_result.py `TransactionMatch.category`.
enum MatchCategory: StringStatus {
    case matchedInvoice, matchedBatch, internalTransfer, awaitingReceipt, noMatch
    case partialPayment, shortPayment, thirdPartyPayer, returnedCheque
    case vendorPayment, vendorUnrecorded
    case unknown(String)

    init(rawValue: String) {
        switch rawValue.lowercased() {
        case "matched_invoice": self = .matchedInvoice
        case "matched_batch": self = .matchedBatch
        case "internal_transfer": self = .internalTransfer
        case "awaiting_receipt": self = .awaitingReceipt
        case "no_match": self = .noMatch
        case "partial_payment": self = .partialPayment
        case "short_payment": self = .shortPayment
        case "third_party_payer": self = .thirdPartyPayer
        case "returned_cheque": self = .returnedCheque
        case "vendor_payment": self = .vendorPayment
        case "vendor_unrecorded": self = .vendorUnrecorded
        default: self = .unknown(rawValue)
        }
    }

    var rawValue: String {
        switch self {
        case .matchedInvoice: return "matched_invoice"
        case .matchedBatch: return "matched_batch"
        case .internalTransfer: return "internal_transfer"
        case .awaitingReceipt: return "awaiting_receipt"
        case .noMatch: return "no_match"
        case .partialPayment: return "partial_payment"
        case .shortPayment: return "short_payment"
        case .thirdPartyPayer: return "third_party_payer"
        case .returnedCheque: return "returned_cheque"
        case .vendorPayment: return "vendor_payment"
        case .vendorUnrecorded: return "vendor_unrecorded"
        case .unknown(let raw): return raw
        }
    }

    var label: String {
        switch self {
        case .matchedInvoice: return L("Matched Invoice")
        case .matchedBatch: return L("Matched Batch")
        case .internalTransfer: return L("Internal Transfer")
        case .awaitingReceipt: return L("Awaiting Receipt")
        case .noMatch: return L("No Match")
        case .partialPayment: return L("Partial Payment")
        case .shortPayment: return L("Short Payment")
        case .thirdPartyPayer: return L("Third-Party Payer")
        case .returnedCheque: return L("Returned Cheque")
        case .vendorPayment: return L("Vendor Payment")
        case .vendorUnrecorded: return L("Vendor Payment Not Recorded")
        case .unknown(let raw): return Self.humanize(raw)
        }
    }

    var tone: StatusTone {
        switch self {
        case .matchedInvoice, .matchedBatch, .vendorPayment: return .success
        case .internalTransfer: return .info
        case .awaitingReceipt, .partialPayment, .shortPayment, .thirdPartyPayer, .vendorUnrecorded: return .warning
        case .noMatch, .returnedCheque: return .danger
        case .unknown: return .neutral
        }
    }

    /// "Cleared" vs "needs review" grouping.
    var isCleared: Bool {
        switch self {
        case .matchedInvoice, .matchedBatch, .internalTransfer, .vendorPayment: return true
        default: return false
        }
    }
}
