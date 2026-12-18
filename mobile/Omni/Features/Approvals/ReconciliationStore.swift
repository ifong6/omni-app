import SwiftUI

/// Shared state for the Reconciliation segment and its pushed ExceptionDetailView.
///
/// Backend facts this encodes:
/// - Runs live IN MEMORY on the server. A restart leaves `lastRunId` pointing at nothing:
///   `summary` then returns all zeros (200), so an empty summary == stale run → clear it.
/// - On some servers the dashboard router isn't registered at all → every call 404s.
///   That is shown as a terminal "unavailable" state (no automatic retry).
@MainActor @Observable
final class ReconciliationStore {
    enum Phase: Equatable {
        /// No saved run.
        case idle
        case loading
        case loaded
        /// Dashboard router missing on this backend (404).
        case unavailable
        /// Load failed with no data to show.
        case failed
    }

    private(set) var phase: Phase = .idle
    private(set) var summary: ReconcileSummary?
    private(set) var exceptions: [ReconcileException] = []
    private(set) var loadError: APIError?
    private(set) var isSeeding = false
    private(set) var isRefreshing = false
    /// Non-fatal error shown above the list (action failures etc.).
    var bannerMessage: String?
    /// Informational note on the empty state (e.g. expired run).
    var notice: String?

    private var loadedRunId: String?
    private var isLoadInFlight = false

    // MARK: Loading

    func loadIfNeeded(env: AppEnvironment) async {
        guard let runId = env.settings.lastRunId else {
            if phase != .unavailable { reset(to: .idle) }
            return
        }
        if isLoadInFlight || isSeeding { return }
        if loadedRunId == runId, phase == .loaded || phase == .unavailable { return }
        await load(env: env)
    }

    /// Loads summary + OPEN exceptions for `settings.lastRunId`.
    func load(env: AppEnvironment) async {
        guard let runId = env.settings.lastRunId else {
            reset(to: .idle)
            return
        }
        let hasData = loadedRunId == runId && summary != nil
        if hasData { isRefreshing = true } else { phase = .loading }
        isLoadInFlight = true
        defer { isRefreshing = false; isLoadInFlight = false }

        do {
            let summary = try await env.api.send(Endpoints.reconcileSummary(runId: runId))
            if summary.totalRecords == 0 && summary.totalExceptions == 0 {
                // Run no longer exists on the server (in-memory store was reset).
                env.settings.lastRunId = nil
                notice = L("The previous run is no longer on the server (it was probably restarted). Load a new one to continue.")
                reset(to: .idle)
                return
            }
            let list = try await env.api.send(Endpoints.reconcileExceptions(runId: runId, status: .open, limit: 500))
            self.summary = summary
            self.exceptions = list.items
            self.loadedRunId = runId
            self.loadError = nil
            self.notice = nil
            phase = .loaded
        } catch {
            let e = APIError.wrap(error)
            // Cancelled (segment switched / view gone): leave state; next .task reloads.
            if e.isCancellation { return }
            if e.isNotFound {
                loadedRunId = runId
                summary = nil
                exceptions = []
                phase = .unavailable
                return
            }
            if hasData {
                bannerMessage = e.localizedDescription
                phase = .loaded
            } else {
                loadError = e
                phase = .failed
            }
        }
    }

    // MARK: Run management

    func seedDemo(env: AppEnvironment) async {
        guard !isSeeding else { return }
        isSeeding = true
        defer { isSeeding = false }
        do {
            let seeded = try await env.api.send(Endpoints.seedReconcileDemo())
            Haptics.success()
            env.settings.lastRunId = seeded.runId
            notice = nil
            bannerMessage = nil
            loadedRunId = nil
            await load(env: env)
        } catch {
            let e = APIError.wrap(error)
            guard !e.isCancellation else { return }
            Haptics.error()
            if e.isNotFound {
                reset(to: .unavailable)
            } else {
                bannerMessage = e.localizedDescription
            }
        }
    }

    func clearRun(env: AppEnvironment) {
        env.settings.lastRunId = nil
        notice = nil
        bannerMessage = nil
        reset(to: .idle)
    }

    /// Lets the user leave the "unavailable" state manually (no auto-retry loop).
    func retryAvailability(env: AppEnvironment) async {
        loadedRunId = nil
        if env.settings.lastRunId != nil {
            await load(env: env)
        } else {
            reset(to: .idle)
        }
    }

    private func reset(to phase: Phase) {
        summary = nil
        exceptions = []
        loadError = nil
        loadedRunId = nil
        self.phase = phase
    }

    // MARK: Actions

    /// Performs `action` on the given exceptions. Optimistically removes them from the
    /// OPEN list (every action moves an exception out of OPEN), then refreshes.
    /// Returns true when every exception was updated.
    @discardableResult
    func perform(_ action: ExceptionAction, on ids: [String], reasoning: String, env: AppEnvironment) async -> Bool {
        guard !ids.isEmpty else { return true }
        let idSet = Set(ids)
        let note = reasoning.trimmingCharacters(in: .whitespacesAndNewlines)
        withAnimation { exceptions.removeAll { idSet.contains($0.id) } }

        var success = true
        do {
            if ids.count == 1 {
                _ = try await env.api.send(Endpoints.performExceptionAction(
                    id: ids[0], action: action, performedBy: env.auth.currentUserId, reasoning: note
                ))
            } else {
                let response = try await env.api.send(Endpoints.bulkExceptionAction(
                    ids: ids, action: action, performedBy: env.auth.currentUserId, reasoning: note
                ))
                let failed = response.results.filter { !$0.isOK }
                if !failed.isEmpty {
                    success = false
                    let detail = failed.compactMap(\.detail).first.map { " (\($0))" } ?? ""
                    bannerMessage = "\(failed.count) of \(ids.count) exceptions couldn't be updated\(detail)."
                }
            }
        } catch {
            let e = APIError.wrap(error)
            if e.isCancellation { return false }
            success = false
            bannerMessage = "\(action.label) failed: \(e.localizedDescription)"
        }

        if success { Haptics.success() } else { Haptics.error() }
        loadedRunId = env.settings.lastRunId
        await load(env: env)   // quiet refresh: restores failed rows, updates summary
        return success
    }
}
