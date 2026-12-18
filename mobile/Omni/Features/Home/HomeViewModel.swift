import Foundation
import Observation

/// Home tab state: yearly summary + jobs (for attention chips and the latest job).
/// OWNER: Wave 2 Agent A.
@MainActor @Observable final class HomeViewModel {
    static let firstYear = 2023
    static var currentYear: Int { Calendar.current.component(.year, from: Date()) }
    /// Current year back to 2023 (web shows the current year plus prior three).
    static var availableYears: [Int] { Array((firstYear...max(firstYear, currentYear)).reversed()) }

    var year: Int = HomeViewModel.currentYear
    private(set) var summary: HomeSummary?
    private(set) var jobs: [DashboardJob] = []
    private(set) var isLoadingSummary = false
    private(set) var isLoadingJobs = false
    private(set) var hasLoaded = false
    var summaryError: APIError?
    var jobsError: APIError?

    var isInitialLoading: Bool { !hasLoaded && summary == nil && jobs.isEmpty }

    /// Most recently created job.
    var latestJob: DashboardJob? { jobs.first }

    /// Every quotation's next step (same rule as Approvals: we sign → send → the client signs back).
    private(set) var quotations: [DashboardQuotation] = []
    var quotationsToSign: Int { quotations.filter { $0.step == .sign }.count }
    var quotationsToSend: Int { quotations.filter { $0.step == .send }.count }
    var awaitingClient: Int { quotations.filter { $0.step == .clientSigned }.count }

    /// First error to surface (summary takes priority).
    var error: APIError? { summaryError ?? jobsError }

    func loadAll(api: APIClient) async {
        async let s: Void = loadSummary(api: api)
        async let j: Void = loadJobs(api: api)
        _ = await (s, j)
        hasLoaded = true
    }

    func loadSummary(api: APIClient) async {
        let requested = year
        isLoadingSummary = true
        defer { isLoadingSummary = false }
        do {
            let result = try await api.send(Endpoints.dashboardSummary(year: requested))
            guard requested == year else { return }   // user switched year meanwhile
            summary = result
            summaryError = nil
        } catch {
            let e = APIError.wrap(error)
            if !e.isCancellation { summaryError = e }
        }
    }

    func loadJobs(api: APIClient) async {
        isLoadingJobs = true
        defer { isLoadingJobs = false }
        do {
            async let jobRows = api.send(Endpoints.dashboardJobs())
            async let quoteRows = api.send(Endpoints.dashboardQuotations())
            let (j, q) = try await (jobRows, quoteRows)
            jobs = j.jobs.sortedNewestFirst()
            quotations = q.quotations
            jobsError = nil
        } catch {
            let e = APIError.wrap(error)
            if !e.isCancellation { jobsError = e }
        }
    }

    func dismissError() {
        summaryError = nil
        jobsError = nil
    }
}
