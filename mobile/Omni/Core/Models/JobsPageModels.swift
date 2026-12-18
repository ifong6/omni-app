import Foundation

// 工作 tab — GET /agent/dashboard/jobs/page and /jobs/page/summary
// (backend/api/services/jobs_page_service.py). Stages are derived server-side
// (finance_agent/services/job_stage.py); labels and details come back localized.

/// One job stage (omni-staged.yaml jobs_page.stage_order).
enum JobPageStage: String, CaseIterable, Identifiable, Hashable, Sendable {
    case toQuote = "to_quote"
    case toSign = "to_sign"
    case awaitingSignature = "awaiting_signature"
    case inProgress = "in_progress"
    case toInvoice = "to_invoice"
    case toCollect = "to_collect"
    case closed

    var id: String { rawValue }
    static let open: [JobPageStage] = [.toQuote, .toSign, .awaitingSignature, .inProgress, .toInvoice, .toCollect]

    var label: String {
        switch self {
        case .toQuote: return L("To quote")
        case .toSign: return L("To sign")
        case .awaitingSignature: return L("Awaiting client signature")
        case .inProgress: return L("In progress")
        case .toInvoice: return L("To invoice")
        case .toCollect: return L("To collect")
        case .closed: return L("Closed")
        }
    }
}

/// The chip row's single selection (`view` on the API).
enum JobsView: Hashable, Sendable {
    case open, overdue, closed, all
    case stage(JobPageStage)

    var apiValue: String {
        switch self {
        case .open: return "open"
        case .overdue: return "overdue"
        case .closed: return "closed"
        case .all: return "all"
        case .stage(let s): return s.rawValue
        }
    }

    var label: String {
        switch self {
        case .open: return L("Open jobs")
        case .overdue: return L("Past due")
        case .closed: return L("Closed")
        case .all: return L("All")
        case .stage(let s): return s.label
        }
    }

}

enum JobsSort: String, CaseIterable, Identifiable, Hashable, Sendable {
    case urgency, updated, due, amount, completed
    var id: String { rawValue }

    var label: String {
        switch self {
        case .urgency: return L("Most urgent")
        case .updated: return L("Recently updated")
        case .due: return L("By deadline")
        case .amount: return L("Amount")
        case .completed: return L("Recently closed")
        }
    }
}

/// 期間: a year (by creation date), every year, or a custom range.
enum JobsPeriod: Hashable, Sendable {
    case year(Int)
    case allYears
    case custom(start: Date, end: Date)

    static var thisYear: JobsPeriod { .year(Calendar.current.component(.year, from: Date())) }

    var chipLabel: String {
        switch self {
        case .year(let y): return String(y)
        case .allYears: return L("All years")
        case .custom: return L("Custom")
        }
    }
}

enum JobsVendorFilter: String, CaseIterable, Identifiable, Hashable, Sendable {
    case bills, unpaid
    var id: String { rawValue }
    var label: String { self == .bills ? L("Has vendor bills") : L("Unpaid to vendors") }
}

/// Everything that decides which jobs the page shows. The chip row, the year chip,
/// the sort menu and the filter sheet all edit this one value.
struct JobsQuery: Hashable, Sendable {
    var period: JobsPeriod = .thisYear
    var view: JobsView? = .open
    /// Set by the filter sheet when its statuses match no single chip.
    var stages: Set<JobPageStage>? = nil
    var followUpOnly = false
    var jobType: JobKind = .all
    var client: String? = nil
    /// 供應商: "bills" = has vendor bills, "unpaid" = still owes a vendor.
    var vendor: JobsVendorFilter? = nil
    var sort: JobsSort = .urgency
    var searchText = ""

    static let `default` = JobsQuery()

    /// The statuses this query selects (the sheet's 狀態 chips).
    var selectedStages: Set<JobPageStage> {
        if let stages { return stages }
        switch view {
        case .stage(let s): return [s]
        case .closed: return [.closed]
        case .all: return Set(JobPageStage.allCases)
        case .open, .overdue: return Set(JobPageStage.open)
        case .none: return []   // nothing picked: no status filter
        }
    }

    var trimmedSearch: String { searchText.trimmingCharacters(in: .whitespacesAndNewlines) }

    func queryItems(includeSort: Bool = true, includeSearch: Bool = true) -> [URLQueryItem] {
        var items: [URLQueryItem] = []
        switch period {
        case .year(let y): items.append(.init(name: "year", value: String(y)))
        case .allYears: items.append(.init(name: "year", value: "0"))
        case .custom(let s, let e):
            items.append(.init(name: "start", value: Self.day.string(from: s)))
            items.append(.init(name: "end", value: Self.day.string(from: e)))
        }
        if let stages, !stages.isEmpty {
            items.append(.init(name: "stages", value: stages.map(\.rawValue).sorted().joined(separator: ",")))
        } else {
            // No chip and no status picked = no status filter: every job in the period.
            items.append(.init(name: "view", value: (view ?? .all).apiValue))
        }
        if followUpOnly { items.append(.init(name: "follow_up_only", value: "true")) }
        switch jobType {
        case .design: items.append(.init(name: "job_type", value: "DESIGN"))
        case .inspection: items.append(.init(name: "job_type", value: "INSPECTION"))
        case .all: break
        }
        if let client { items.append(.init(name: "client", value: client)) }
        if let vendor { items.append(.init(name: "vendor", value: vendor.rawValue)) }
        if includeSort { items.append(.init(name: "sort", value: sort.rawValue)) }
        if includeSearch, !trimmedSearch.isEmpty { items.append(.init(name: "q", value: trimmedSearch)) }
        return items
    }

    private static let day: DateFormatter = {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd"
        return f
    }()
}

// MARK: - Responses

struct JobsPageResponse: Decodable, Sendable {
    var groups: [JobsPageGroup]
    var items: [JobsPageItem]
    var total: Int

    enum CodingKeys: String, CodingKey { case groups, items, total }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        groups = c.lenientArray(JobsPageGroup.self, .groups)
        items = c.lenientArray(JobsPageItem.self, .items)
        total = c.lenientInt(.total) ?? items.count
    }
}

struct JobsPageGroup: Decodable, Hashable, Sendable, Identifiable {
    var id: String
    var label: String?
    var count: Int
    var caption: String?
    var totalText: String?

    enum CodingKeys: String, CodingKey {
        case id, label, count, caption
        case totalText = "total_text"
    }
}

struct JobsPageItem: Decodable, Hashable, Sendable, Identifiable {
    var id: String
    var jobNo: String
    var project: String
    var client: String?
    var group: String?
    var stage: String
    var stageLabel: String
    var stageDetail: String?
    var tone: String?
    var needsFollowUp: Bool
    var isPriorYear: Bool
    var amount: Double?
    var amountIsDraft: Bool
    /// The job's latest quotation (待我簽署 → sign it, 待客戶簽回 → mark it signed back).
    var quoNo: String?
    /// 「供應商單逾期 N 日」 when a vendor bill on the job is past its deadline (a 需跟進 reason).
    var vendorOverdue: String?

    enum CodingKeys: String, CodingKey {
        case id, project, client, group, stage, tone, amount
        case jobNo = "job_no"
        case stageLabel = "stage_label"
        case stageDetail = "stage_detail"
        case needsFollowUp = "needs_follow_up"
        case isPriorYear = "is_prior_year"
        case amountIsDraft = "amount_is_draft"
        case quoNo = "quo_no"
        case vendorOverdue = "vendor_overdue"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        jobNo = c.lenientString(.jobNo) ?? ""
        id = c.lenientString(.id) ?? jobNo
        project = c.lenientString(.project) ?? jobNo
        client = c.lenientString(.client)
        group = c.lenientString(.group)
        stage = c.lenientString(.stage) ?? ""
        stageLabel = c.lenientString(.stageLabel) ?? ""
        stageDetail = c.lenientString(.stageDetail)
        tone = c.lenientString(.tone)
        needsFollowUp = c.lenientBool(.needsFollowUp) ?? false
        isPriorYear = c.lenientBool(.isPriorYear) ?? false
        amount = c.lenientDouble(.amount)
        amountIsDraft = c.lenientBool(.amountIsDraft) ?? false
        quoNo = c.lenientString(.quoNo)
        vendorOverdue = c.lenientString(.vendorOverdue)
    }

    var pageStage: JobPageStage? { JobPageStage(rawValue: stage) }
}

extension Endpoints {
    /// `GET /agent/dashboard/jobs/page` — grouped rows for the 工作 tab.
    static func jobsPage(_ query: JobsQuery) -> Endpoint<JobsPageResponse> {
        Endpoint(service: .main, method: .get, path: "/agent/dashboard/jobs/page",
                 query: query.queryItems() + [URLQueryItem(name: "lang", value: AppLanguage.current.rawValue)])
    }

    /// `GET /agent/dashboard/jobs/tiles` — the 工作 tab's grid counts.
    static func jobsTiles() -> Endpoint<JobsTilesResponse> {
        Endpoint(service: .main, method: .get, path: "/agent/dashboard/jobs/tiles")
    }
}

// MARK: - Tiles (GET /agent/dashboard/jobs/tiles)

/// One place to go from the 工作 grid: a tile, or a row under it.
enum JobsTile: Hashable, Sendable {
    case overdue, open
    case stage(JobPageStage)
    case closed(year: Int)
    case vendorUnpaid, all

    /// The grid's order (a tile at 0 is hidden). 已逾期 leads (everything past a date); 未付供應商
    /// sits after 待收款: money out after money in. 未完成 is a row under the grid, not a tile:
    /// it is the stage tiles added up, not something to act on.
    static let grid: [JobsTile] = [.overdue] + JobPageStage.open.map { .stage($0) } + [.vendorUnpaid]

    var apiId: String {
        switch self {
        case .overdue: return "overdue"
        case .open: return "open"
        case .stage(let s): return s.rawValue
        case .closed: return "closed"
        case .vendorUnpaid: return "vendor_unpaid"
        case .all: return "all"
        }
    }

    /// What the tile stands for (IconHue): quotation steps blue, work teal, invoices &
    /// bills orange, money in green, attention amber (已逾期, on its amber tile), overviews slate.
    var hue: IconHue {
        switch self {
        case .overdue: return .amber
        case .open, .closed, .all, .stage(.closed): return .slate
        case .stage(.toQuote), .stage(.toSign), .stage(.awaitingSignature): return .blue
        case .stage(.inProgress): return .teal
        case .stage(.toInvoice), .vendorUnpaid: return .orange
        case .stage(.toCollect): return .green
        }
    }

    /// Tile / row icon.
    var icon: String {
        switch self {
        case .overdue: return "exclamationmark.circle.fill"
        case .open: return "tray.full.fill"
        case .stage(.toQuote): return "doc.badge.plus"
        case .stage(.toSign): return "signature"
        case .stage(.awaitingSignature): return "hourglass"
        case .stage(.inProgress): return "hammer.fill"
        case .stage(.toInvoice): return "doc.text.fill"
        case .stage(.toCollect): return "arrow.down.circle.fill"   // money in
        case .stage(.closed): return "checkmark.circle.fill"
        case .closed: return "archivebox.fill"
        case .vendorUnpaid: return "arrow.up.circle.fill"           // money out
        case .all: return "list.bullet"
        }
    }

    var title: String {
        switch self {
        case .overdue: return L("Past due")
        case .open: return L("Open work")
        case .stage(let s): return s.label
        case .closed(let y): return L("Closed · %@", String(y))
        case .vendorUnpaid: return L("Unpaid to vendors")
        case .all: return L("All jobs")
        }
    }

    /// The list behind the tile. Open work shows from every year; 已完成 is one year.
    var query: JobsQuery {
        var q = JobsQuery()
        q.period = .allYears
        switch self {
        case .overdue: q.view = .overdue
        case .open: q.view = .open
        case .stage(let s): q.view = .stage(s)
        case .closed(let y): q.view = .closed; q.period = .year(y); q.sort = .completed
        case .vendorUnpaid: q.view = .all; q.vendor = .unpaid
        case .all: q.view = .all; q.sort = .updated
        }
        return q
    }

    /// Sort choices in the list's menu.
    var sorts: [JobsSort] {
        switch self {
        case .closed: return [.completed, .updated, .amount]
        case .all: return [.updated, .urgency, .amount]
        default: return [.urgency, .updated, .due, .amount]
        }
    }
}

struct JobsTilesResponse: Decodable, Sendable {
    struct Tile: Decodable, Sendable {
        var id: String
        var count: Int
        var amount: Double?
        var critical: Int?
        /// 待收款 / 未付供應商: how many of them are past their due date.
        var overdue: Int?
        /// 待開報價 / 待我簽署 / 待客戶簽回: days the oldest one has waited.
        var oldestDays: Int?
        /// 進行中: jobs past their deadline, and the next deadline (yyyy-MM-dd).
        var late: Int?
        var nextDeadline: String?
        /// 已逾期: what is in it (a job late two ways counts in both).
        var clientOverdue: Int?
        var vendorOverdue: Int?
        var pastDeadline: Int?

        enum CodingKeys: String, CodingKey {
            case id, count, amount, critical, overdue, late
            case oldestDays = "oldest_days"
            case nextDeadline = "next_deadline"
            case clientOverdue = "client_overdue"
            case vendorOverdue = "vendor_overdue"
            case pastDeadline = "past_deadline"
        }
    }

    var tiles: [Tile]
    var closedThisYear: Int
    var vendorUnpaid: Int
    var all: Int
    var year: Int
    var years: [Int]
    /// Waiting longer than this (days) turns a tile's 「最舊 N 日」 amber.
    var followUpDays: Int

    enum CodingKeys: String, CodingKey {
        case tiles, all, year, years
        case followUpDays = "follow_up_days"
        case closedThisYear = "closed_this_year"
        case vendorUnpaid = "vendor_unpaid"
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        tiles = c.lenientArray(Tile.self, .tiles)
        closedThisYear = c.lenientInt(.closedThisYear) ?? 0
        vendorUnpaid = c.lenientInt(.vendorUnpaid) ?? 0
        all = c.lenientInt(.all) ?? 0
        year = c.lenientInt(.year) ?? Calendar.current.component(.year, from: Date())
        years = (try? c.decode([Int].self, forKey: .years)) ?? [year]
        followUpDays = c.lenientInt(.followUpDays) ?? 7
    }

    func tile(_ t: JobsTile) -> Tile? { tiles.first { $0.id == t.apiId } }
}
