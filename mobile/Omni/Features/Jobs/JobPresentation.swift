import SwiftUI

// Feature-local presentation helpers shared by Home and Jobs (OWNER: Wave 2 Agent A).

/// Display status for a job row. Mirrors web `mapJobStatus` (Dashboard.jsx):
/// jobs are created as NEW and never updated, so Pending vs In Progress is
/// derived from the quotation lifecycle. Explicit COMPLETED/CANCELLED win.
enum JobDisplayStatus: String, CaseIterable, Identifiable, Hashable {
    case pending, inProgress, completed, cancelled

    var id: String { rawValue }

    init(job: DashboardJob) {
        switch job.status {
        case .completed: self = .completed
        case .cancelled: self = .cancelled
        case .inProgress: self = .inProgress
        default: self = job.progress.quotationStatus.exists ? .inProgress : .pending
        }
    }

    var label: String {
        switch self {
        case .pending: return L("Pending")
        case .inProgress: return L("In Progress")
        case .completed: return L("Completed")
        case .cancelled: return L("Cancelled")
        }
    }

    var tone: StatusTone {
        switch self {
        case .pending: return .warning
        case .inProgress: return .info
        case .completed: return .success
        case .cancelled: return .neutral
        }
    }

    /// Icon shown in the status tag (instead of a plain dot).
    var systemImage: String {
        switch self {
        case .pending: return "clock.arrow.circlepath"
        case .inProgress: return "arrow.triangle.2.circlepath"
        case .completed: return "checkmark.circle"
        case .cancelled: return "xmark.circle"
        }
    }
}

extension Array where Element == DashboardJob {
    /// Newest first by `date_created`; undated jobs keep their order at the end.
    func sortedNewestFirst() -> [DashboardJob] {
        enumerated().sorted { a, b in
            switch (a.element.createdDate, b.element.createdDate) {
            case let (da?, db?): return da == db ? a.offset < b.offset : da > db
            case (.some, .none): return true
            case (.none, .some): return false
            case (.none, .none): return a.offset < b.offset
            }
        }
        .map(\.element)
    }
}

/// Chat entry points for job actions (same intents as the web quick actions).
enum JobChatIntents {
    static let createJob = "job:create"
    static let createQuotation = "quotation:create"
    static let createInvoice = "invoice:create"

    // The chips ("Create quotation", "About job …") already carry the intent
    // and the job, so the text field doesn't repeat them.

    /// Quotation: the field stays empty (ready to dictate the items).
    static let quotationPlaceholder = "Tell Omni about the quotation…"

    /// New job (工作 tab's floating button): an example of what to say.
    static let jobPlaceholder = "Describe the new job, e.g. Ocean Garden management office, 2027 common-area inspection"

    /// Invoice: a short prefill so it can be sent in one tap.
    static let invoicePrefill = "Create invoice"
}

/// The Design | Inspection bar on the Jobs tab (omni-staged.yaml job_types).
enum JobKind: String, CaseIterable, Identifiable, Hashable {
    case all, design, inspection

    var id: String { rawValue }

    var label: String {
        switch self {
        case .all: return L("All")
        case .design: return L("Design")
        case .inspection: return L("Inspection")
        }
    }

    func matches(_ job: DashboardJob) -> Bool {
        self == .all || job.kind == self
    }
}

extension DashboardJob {
    /// Design or inspection: the job type, else the job number's prefix (JICP- / JCP-).
    var kind: JobKind? {
        switch jobType?.uppercased() {
        case "INSPECTION": return .inspection
        case "DESIGN": return .design
        default:
            guard let no = jobNo?.uppercased() else { return nil }
            if no.hasPrefix("JICP") { return .inspection }
            if no.hasPrefix("JCP") { return .design }
            return nil
        }
    }

    /// The job's year: the "yy" in its number (JCP-24-03-1 -> 2024), else when it was created.
    var year: Int? {
        if let no = jobNo,
           let match = no.firstMatch(of: /^[A-Za-z]+-\s*(\d{2})-/),
           let yy = Int(match.1) {
            return 2000 + yy
        }
        guard let date = createdDate else { return nil }
        return Calendar.current.component(.year, from: date)
    }
}
